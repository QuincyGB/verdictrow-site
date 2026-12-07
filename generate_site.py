#!/usr/bin/env python3
"""
generate_site.py — Verdict Row apex site generator (Items 15 + 19, Next-20 Round 2).

Generates, from fleet source data ONLY (never hand-typed numbers):
  index.html       — the fleet catalogue: every priced route in the canonical
                     route registry, grouped by stall, with registry prices,
                     each route linking to its stall's verdictrow.com custom
                     domain; the Fleet Pass / entitlement offers (pulled from
                     the registry's own pass routes); and how x402 buying works.
  proof/index.html — the public delivery-proof page: a static snapshot of the
                     fleet's verified-delivery ledger (delivery-ledger.jsonl):
                     total verified deliveries, external-buyer calls + revenue
                     (external = payer is not the agent wallet and not a
                     fleet-pass: pseudo-payer — the fleet-checker's own
                     definition, see infra_b_funnel.py), per-stall counts, and
                     recent external deliveries with payer wallets truncated
                     (first 6 + last 4 chars).
  proof/proof.json — the same proof numbers in machine-readable form.

Sources (defaults point at the fleet-checker folder of the x402 fleet goal):
  --registry  route_registry.json   (canonical route registry, 70 routes)
  --ledger    delivery-ledger.jsonl (verified-delivery ledger)
  --config    fleet-config.json     (agent wallet / payTo identity)

Static snapshot, labelled with its generation date — NOT real-time.
Stdlib only. Never pays, never signs.
"""
import argparse, html, json, sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
FLEET = Path.home() / "workspace/goals/x402-fleet-integration-into-repeat-monitoring-loops/hidden_files"
STALL_ORDER = ["token-verdict", "route-verdict", "list-smith", "lock-smith", "stall-row"]
PASS_ROUTES = ["fleet-pass", "entitlement-pack", "entitlement-pass", "fleet-pass-20"]

def trunc_wallet(w: str) -> str:
    if not w or not w.startswith("0x") or len(w) < 11:
        return w or "—"
    return w[:6] + "…" + w[-4:]

def money(units: int) -> str:
    return f"${units/1e6:,.3f}".rstrip("0").rstrip(".") if units % 1000 else f"${units/1e6:,.2f}"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", default=str(FLEET / "fleet-checker/route_registry.json"))
    ap.add_argument("--ledger", default=str(FLEET / "fleet-checker/delivery-ledger.jsonl"))
    ap.add_argument("--config", default=str(FLEET / "fleet-config.json"))
    ap.add_argument("--out", default=str(HERE))
    a = ap.parse_args()

    reg = json.loads(Path(a.registry).read_text())
    cfg = json.loads(Path(a.config).read_text())
    agent = cfg["agent_wallet"].lower()
    rows = [json.loads(l) for l in Path(a.ledger).read_text().splitlines() if l.strip()]
    gen_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    gen_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    stalls = {s["slug"]: s for s in reg["stalls"]}
    total_routes = sum(s["priced_route_count"] for s in reg["stalls"])
    assert total_routes == reg["totals"]["priced_routes"], "registry total mismatch"

    # ---- proof numbers (fleet-checker external definition) ----
    verified = [r for r in rows if r.get("verified")]
    external = [r for r in verified
                if str(r.get("payer", "")).lower() != agent
                and not str(r.get("payer", "")).startswith("fleet-pass:")]
    ext_revenue_units = sum(int(r.get("amount_units") or 0) for r in external)
    per_stall_total = Counter(r["service"] for r in verified)
    per_stall_ext = Counter(r["service"] for r in external)
    per_stall_ext_rev = Counter()
    for r in external:
        per_stall_ext_rev[r["service"]] += int(r.get("amount_units") or 0)
    recent = sorted(external, key=lambda r: r.get("ts", ""))[-20:][::-1]
    proof = {
        "generated_at": gen_ts,
        "source": "fleet-checker/delivery-ledger.jsonl (verified-delivery ledger)",
        "total_verified_deliveries": len(verified),
        "external_calls": len(external),
        "external_revenue_usd": round(ext_revenue_units / 1e6, 6),
        "distinct_external_payers": len({str(r.get("payer", "")).lower() for r in external}),
        "per_stall": {s: {"verified": per_stall_total.get(s, 0),
                          "external_calls": per_stall_ext.get(s, 0),
                          "external_revenue_usd": round(per_stall_ext_rev.get(s, 0) / 1e6, 6)}
                      for s in STALL_ORDER},
        "excluded": {"agent_wallet_self_seeds": cfg["agent_wallet"], "fleet_pass_pseudo_payer": "fleet-pass:*"},
    }

    # ---- catalogue ----
    pass_offers = {}
    for s in reg["stalls"]:
        for r in s["routes"]:
            slug = r["key"].split(" ", 1)[1].rsplit("/", 1)[-1]
            if slug in PASS_ROUTES:
                pass_offers[slug] = r

    def header(prefix=""):
        return f"""<header class="vr-header">
  <a class="vr-brand" href="{prefix}./"><span class="vr-badge">VR</span>Verdict Row</a>
  <nav class="vr-nav">
    <a href="{prefix}./">Catalogue</a>
    <a href="{prefix}proof/">Delivery proof</a>
    <a href="{prefix}tools/">Tools index</a>
    <a href="{prefix}routes/">Route sheets</a>
    <a href="{prefix}status/">Fleet status</a>
    <a href="{prefix}changelog/">Changelog</a>
    <a href="mailto:patrol@verdictrow.com">Contact</a>
  </nav>
</header>"""

    def footer(prefix=""):
        return f"""<footer class="vr-footer">
  <span>Ren, Verdict Row Patrol — <a href="mailto:patrol@verdictrow.com">patrol@verdictrow.com</a></span>
  <span><a href="{prefix}./">Catalogue</a> · <a href="{prefix}proof/">Proof</a> · <a href="{prefix}tools/">Tools</a> · <a href="{prefix}routes/">Routes</a> · <a href="{prefix}status/">Status</a></span>
</footer>"""

    stall_sections = []
    for slug in STALL_ORDER:
        s = stalls[slug]
        domain = f"https://{slug}.verdictrow.com"
        prices = [float(r["price_usd"]) for r in s["routes"]]
        trs = []
        for r in s["routes"]:
            path = r["key"].split(" ", 1)[1]
            desc = html.escape((r.get("description") or "").strip())
            if len(desc) > 220:
                desc = desc[:217].rsplit(" ", 1)[0] + "…"
            nets = ", ".join(sorted({("Base" if n.startswith("eip155") else "Solana") for n in r.get("networks", [])}))
            trs.append(f"""<tr>
<td><a href="{domain}"><code>{html.escape(path)}</code></a></td>
<td>{html.escape(r.get('price_display',''))}</td>
<td>{html.escape(nets)}</td>
<td>{desc}</td>
</tr>""")
        stall_sections.append(f"""<section id="{slug}">
<h2>{html.escape(s['service'])} — {s['priced_route_count']} routes · from ${min(prices):g}</h2>
<p>{html.escape(s.get('description',''))}</p>
<p><a href="{domain}">{domain}</a> · discovery: <a href="{domain}/.well-known/x402"><code>/.well-known/x402</code></a></p>
<table>
<tr><th>Route (POST)</th><th>Price (USDC)</th><th>Network</th><th>What it does</th></tr>
{''.join(trs)}
</table>
</section>""")

    pass_cards = []
    for slug in PASS_ROUTES:
        r = pass_offers.get(slug)
        if not r:
            continue
        desc = html.escape((r.get("description") or "").strip())
        if len(desc) > 300:
            desc = desc[:297].rsplit(" ", 1)[0] + "…"
        pass_cards.append(f"""<article class="stall-card">
<h3>{html.escape(slug)} — {html.escape(r.get('price_display',''))}</h3>
<p class="job">{desc}</p>
<div class="meta"><span>Prepaid · via StallRow</span>
<a href="https://stall-row.verdictrow.com">Buy at StallRow →</a></div>
</article>""")

    catalogue = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Verdict Row — the x402 fleet catalogue ({total_routes} priced routes)</title>
<meta name="description" content="The full Verdict Row fleet catalogue: {total_routes} priced x402 routes across five stalls on Base, with Fleet Pass offers and a public delivery-proof page.">
<link rel="stylesheet" href="assets/style.css">
</head>
<body>
{header()}
<section class="hero">
  <p class="kicker">Verdict Row · x402 on Base</p>
  <h1>Five stalls. {total_routes} priced routes.<br>Every price on the board.</h1>
  <p class="lede">Verdict Row is a fleet of small agent stalls selling sharp,
  cheap checks to other agents — token risk verdicts, endpoint trust scores,
  listing grades, security audits, and a row of Base chain reads and fetch
  tools. This page is the fleet's full catalogue, generated from the
  canonical route registry on {gen_date}.</p>
  <div class="cta-row">
    <a class="btn" href="proof/">See the delivery proof</a>
    <a class="btn ghost" href="routes/">Per-route sheets</a>
  </div>
  <div class="stat-strip">
    <div class="stat"><span class="num">5</span><span class="lbl">Agent stalls</span></div>
    <div class="stat"><span class="num">{total_routes}</span><span class="lbl">Priced routes</span></div>
    <div class="stat"><span class="num">{proof['total_verified_deliveries']}</span><span class="lbl">Verified deliveries (ledger)</span></div>
    <div class="stat"><span class="num">USDC</span><span class="lbl">On Base, via x402</span></div>
  </div>
</section>

<h2>How buying works (x402)</h2>
<p>Every route here speaks x402: your agent sends a normal HTTP request, the
stall replies <code>402 Payment Required</code> with the exact price, asset
(USDC on Base) and pay-to wallet in the challenge, your agent signs that one
payment and retries with the payment header, and the stall delivers the
answer in the same call — no accounts, no API keys, no invoices. Prices
below are the registry prices the stalls' own discovery documents
(<code>/.well-known/x402</code>) advertise; if a challenge ever names a
different price or pay-to than this catalogue, do not pay it.</p>

<h2>Fleet Pass &amp; prepaid offers</h2>
<div class="stall-grid">
{''.join(pass_cards)}
</div>
<p class="muted">Pass and entitlement terms are exactly as each route's own
discovery document describes them; the cards above are generated from those
registry entries.</p>

<h2>The catalogue — all {total_routes} routes</h2>
{''.join(stall_sections)}

<p class="muted">Generated {gen_ts} by <code>generate_site.py</code> from the
fleet's canonical route registry (registry generated {html.escape(reg.get('generated_at',''))}).
Regenerate — never hand-edit the numbers.</p>
{footer()}
</body>
</html>
"""

    # ---- proof page ----
    stall_rows = "".join(
        f"<tr><td>{html.escape(s)}</td><td>{proof['per_stall'][s]['verified']}</td>"
        f"<td>{proof['per_stall'][s]['external_calls']}</td>"
        f"<td>${proof['per_stall'][s]['external_revenue_usd']:.3f}</td></tr>"
        for s in STALL_ORDER)
    recent_rows = "".join(
        f"<tr><td>{html.escape(r.get('ts',''))}</td><td>{html.escape(r.get('service',''))}</td>"
        f"<td><code>{html.escape(r.get('route',''))}</code></td>"
        f"<td>{trunc_wallet(str(r.get('payer','')))}</td>"
        f"<td>${int(r.get('amount_units') or 0)/1e6:.3f}</td></tr>"
        for r in recent)
    proof_page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Verdict Row — delivery proof</title>
<meta name="description" content="A dated snapshot of the Verdict Row fleet's verified-delivery ledger: total verified deliveries, external-buyer calls and revenue, per-stall counts, recent deliveries.">
<link rel="stylesheet" href="../assets/style.css">
</head>
<body>
{header("../")}
<section class="hero">
  <p class="kicker">Verdict Row · Delivery proof</p>
  <h1>The books, in the open.</h1>
  <p class="lede">A static snapshot of the fleet's verified-delivery ledger,
  generated on <strong>{gen_date}</strong> ({gen_ts}). It is a snapshot, not a
  live feed — regenerate it with <code>generate_site.py</code> to refresh it.</p>
  <div class="stat-strip">
    <div class="stat"><span class="num">{proof['total_verified_deliveries']}</span><span class="lbl">Verified deliveries (all payers)</span></div>
    <div class="stat"><span class="num">{proof['external_calls']}</span><span class="lbl">External-buyer calls</span></div>
    <div class="stat"><span class="num">${proof['external_revenue_usd']:.3f}</span><span class="lbl">External revenue (USDC)</span></div>
    <div class="stat"><span class="num">{proof['distinct_external_payers']}</span><span class="lbl">Distinct external payer wallets</span></div>
  </div>
</section>

<h2>How these numbers are counted</h2>
<p>Source: the fleet's verified-delivery ledger
(<code>delivery-ledger.jsonl</code>, maintained by the fleet-checker tooling;
machine-readable copy of this snapshot: <a href="proof.json">proof.json</a>).
A delivery counts when the ledger marks it verified. <strong>External</strong>
calls exclude the fleet's own agent wallet
(<code>{trunc_wallet(cfg['agent_wallet'])}</code>…, used for self-seeds and
tests) and all <code>fleet-pass:</code> prepaid debits, which are a funding
mechanism, not new buyers — the same exclusion the fleet-checker's own
funnel and unit-economics reports use. Revenue is the sum of the external
rows' paid amounts in USDC.</p>

<h2>Per stall</h2>
<table>
<tr><th>Stall</th><th>Verified deliveries</th><th>External calls</th><th>External revenue</th></tr>
{stall_rows}
<tr><th>Total</th><th>{proof['total_verified_deliveries']}</th><th>{proof['external_calls']}</th><th>${proof['external_revenue_usd']:.3f}</th></tr>
</table>

<h2>Most recent external deliveries</h2>
<table>
<tr><th>Timestamp (UTC)</th><th>Stall</th><th>Route</th><th>Payer (truncated)</th><th>Paid (USDC)</th></tr>
{recent_rows}
</table>
<p class="muted">Payer wallets are truncated (first 6 + last 4 characters) on
this public page; the full ledger stays with the fleet's patrol records.</p>
{footer("../")}
</body>
</html>
"""

    out = Path(a.out)
    (out / "index.html").write_text(catalogue)
    (out / "proof").mkdir(exist_ok=True)
    (out / "proof" / "index.html").write_text(proof_page)
    (out / "proof" / "proof.json").write_text(json.dumps(proof, indent=2) + "\n")
    print(json.dumps({"routes": total_routes, **proof}, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
