#!/usr/bin/env python3
"""
generate_site.py — Verdict Row apex site generator (Items 15 + 19, Next-20 Round 2;
Round 3 items 7 + 12 + 14, 2026-12-08).

Generates, from fleet source data ONLY (never hand-typed numbers):
  index.html       — the fleet catalogue: every priced route in the canonical
                     route registry, grouped by stall, with registry prices,
                     each route linking to its stall's verdictrow.com custom
                     domain; and how x402 buying works. Round 3 item 7: the
                     Fleet Pass / entitlement offers are REMOVED (owner pulled
                     every $5+ offer 2026-12-08) — the four prepaid pass /
                     entitlement routes are excluded from the catalogue and
                     the section is replaced with sub-$5 mini-bundles whose
                     component prices come from the registry.
  proof/index.html — the public delivery-proof page: a static snapshot of the
                     fleet's verified-delivery ledger (delivery-ledger.jsonl):
                     total verified deliveries, external-buyer calls + revenue
                     (external = payer is not the agent wallet and not a
                     fleet-pass: pseudo-payer — the fleet-checker's own
                     definition, see infra_b_funnel.py), per-stall counts, and
                     recent external deliveries with payer wallets truncated
                     (first 6 + last 4 chars). Round 3 item 12 adds a
                     repeat-buyer section on the ORGANIC definition (the
                     repeat-buyer radar's: also excluding the payTo wallet,
                     a known dust sender, and the Settled scout — labelled).
  proof/proof.json — the same proof numbers in machine-readable form.
  watch/index.html — Round 3 item 14: the watch-subscription landing page
                     (the $0.30 / 10-checks subscription and the one-shot
                     watch routes it covers, prices from the registry).

Sources (defaults point at the fleet-checker folder of the x402 fleet goal):
  --registry  route_registry.json   (canonical route registry)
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
# Round 3 item 7: the prepaid pass / entitlement routes are pulled
# from the catalogue entirely — no $5+ offer appears anywhere on
# the site. They stay real registry routes; they are not offered
# here.
PASS_ROUTES = ["fleet-pass", "entitlement-pack", "entitlement-pass", "fleet-pass-20"]
# The repeat-buyer radar's organic exclusions (repeat_buyer_radar.py).
SETTLED_SCOUT = "0xa1d1c0cf717402ff3651aa4873ccf96410b01978"
DUST_SENDERS = {"0xa4f19377ee9b139122e629dc63b05b8491a53de2"}
# Mini-bundles (sub-five-dollar) (mirror stall-row services/bundles.py — the
# same four bundles the stalls offer in-band; component prices are
# read from the registry below, never hand-typed).
BUNDLES = [
    ("change-watcher-starter", "Change-Watcher Starter",
     "One change check, the change feed it reads from, and ten scheduled watch checks — the whole monitoring loop for one target, each leg at its listed price.",
     [("stall-row", "/v1/recheck"), ("stall-row", "/v1/index/changes"), ("stall-row", "/v1/watch-subscription")]),
    ("video-shelf", "Video Shelf",
     "Search YouTube, then pull the transcript and the full details for a result — the shelf the tube-search buyers already walk, priced leg by leg.",
     [("stall-row", "/v1/tube-search"), ("stall-row", "/v1/video-transcript"), ("stall-row", "/v1/video-details")]),
    ("wallet-safety-pair", "Wallet Safety Pair (cross-stall)",
     "StallRow's counterparty report on a wallet, plus LockSmith's approval check on the same wallet. Two stalls, two listed prices, linked not merged: each leg is bought at its own stall through its own 402.",
     [("stall-row", "/v1/counterparty-report"), ("lock-smith", "/v1/approval-check")]),
    ("deep-research-pair", "Deep Research Pair",
     "The deep orchestration run plus the full due-diligence pack on the same target — the fleet's two heaviest one-shot reads, together still under $0.50.",
     [("stall-row", "/v1/orchestrate/deep"), ("stall-row", "/v1/due-diligence-pack")]),
]
# Watch subscriptions (Round 3 item 14): the subscription route and
# the one-shot watch routes it covers.
WATCH_SUB_ROUTE = ("stall-row", "/v1/watch-subscription")
WATCH_ONESHOTS = [
    ("lock-smith", "/v1/contract-watch"),
    ("lock-smith", "/v1/approval-watch"),
    ("token-verdict", "/v1/verdict-watch"),
    ("stall-row", "/v1/counterparty-watch"),
]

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
    registry_routes = sum(s["priced_route_count"] for s in reg["stalls"])
    assert registry_routes == reg["totals"]["priced_routes"], "registry total mismatch"

    def route_slug(r):
        return r["key"].split(" ", 1)[1].rsplit("/", 1)[-1]

    def is_pulled(r):
        return route_slug(r) in PASS_ROUTES

    # Displayed catalogue = registry routes minus the pulled $5+
    # prepaid offers (Round 3 item 7).
    total_routes = registry_routes - sum(
        1 for s in reg["stalls"] for r in s["routes"] if is_pulled(r)
    )
    price_by_route = {}
    for s in reg["stalls"]:
        for r in s["routes"]:
            price_by_route[(s["slug"], r["key"].split(" ", 1)[1])] = r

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

    # ---- repeat-buyer section (Round 3 item 12, ORGANIC set) ----
    # The radar's definition: verified rows minus agent self-seeds,
    # the payTo wallet, the dust sender, the Settled scout
    # (seller-requested/comped test purchases — labelled, not
    # buyers), and fleet-pass: prepaid debits (a funding mechanism).
    payto = str(cfg.get("payTo", "")).lower()
    organic = [r for r in verified
               if str(r.get("payer", "")).lower() not in ({agent, payto, SETTLED_SCOUT} | DUST_SENDERS)
               and not str(r.get("payer", "")).startswith("fleet-pass:")]
    by_payer = {}
    for r in organic:
        by_payer.setdefault(str(r.get("payer", "")).lower(), []).append(r)
    repeat_payers = {p: rs for p, rs in by_payer.items() if len(rs) >= 2}
    route_rev = Counter(); route_calls = Counter(); route_buyers = {}
    for r in organic:
        k = (r["service"], r["route"])
        route_rev[k] += int(r.get("amount_units") or 0)
        route_calls[k] += 1
        route_buyers.setdefault(k, set()).add(str(r.get("payer", "")).lower())
    top_routes = [
        {"service": s, "route": p, "calls": route_calls[(s, p)],
         "distinct_buyers": len(route_buyers[(s, p)]),
         "revenue_usd": round(route_rev[(s, p)] / 1e6, 6)}
        for (s, p) in sorted(route_rev, key=lambda k: -route_rev[k])[:10]
    ]
    repeat_list = [
        {"payer_truncated": trunc_wallet(p),
         "calls": len(rs),
         "revenue_usd": round(sum(int(r.get("amount_units") or 0) for r in rs) / 1e6, 6),
         "distinct_routes": len({r["route"] for r in rs}),
         "first_seen": min(r.get("ts", "") for r in rs),
         "last_seen": max(r.get("ts", "") for r in rs)}
        for p, rs in sorted(repeat_payers.items(), key=lambda kv: -len(kv[1]))
    ]
    repeat_section = {
        "definition": ("organic = verified deliveries excluding the agent wallet "
                       "(self-seeds/tests), the payTo wallet, a known dust sender, "
                       "the Settled scout (labelled; seller-requested/comped test "
                       "purchases), and fleet-pass: prepaid debits"),
        "organic_calls": len(organic),
        "organic_revenue_usd": round(sum(int(r.get("amount_units") or 0) for r in organic) / 1e6, 6),
        "unique_external_payers": len(by_payer),
        "repeat_payer_count": len(repeat_payers),
        "repeat_payers": repeat_list,
        "top_routes_by_organic_revenue": top_routes,
        "settled_scout_labelled": trunc_wallet(SETTLED_SCOUT),
        "settled_scout_calls_excluded": sum(
            1 for r in verified if str(r.get("payer", "")).lower() == SETTLED_SCOUT),
    }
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
        "repeat_buyers": repeat_section,
    }

    # ---- catalogue ----

    def header(prefix=""):
        return f"""<header class="vr-header">
  <a class="vr-brand" href="{prefix}./"><span class="vr-badge">VR</span>Verdict Row</a>
  <nav class="vr-nav">
    <a href="{prefix}./">Catalogue</a>
    <a href="{prefix}watch/">Watch subscriptions</a>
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
  <span><a href="{prefix}./">Catalogue</a> · <a href="{prefix}watch/">Watch</a> · <a href="{prefix}proof/">Proof</a> · <a href="{prefix}tools/">Tools</a> · <a href="{prefix}routes/">Routes</a> · <a href="{prefix}status/">Status</a></span>
</footer>"""

    stall_sections = []
    for slug in STALL_ORDER:
        s = stalls[slug]
        domain = f"https://{slug}.verdictrow.com"
        shown = [r for r in s["routes"] if not is_pulled(r)]
        prices = [float(r["price_usd"]) for r in shown]
        trs = []
        for r in shown:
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
<h2>{html.escape(s['service'])} — {len(shown)} routes · from ${min(prices):g}</h2>
<p>{html.escape(s.get('description',''))}</p>
<p><a href="{domain}">{domain}</a> · discovery: <a href="{domain}/.well-known/x402"><code>/.well-known/x402</code></a></p>
<table>
<tr><th>Route (POST)</th><th>Price (USDC)</th><th>Network</th><th>What it does</th></tr>
{''.join(trs)}
</table>
</section>""")

    bundle_cards = []
    for bid, name, why, comps in BUNDLES:
        total = 0.0
        legs = []
        for (cslug, cpath) in comps:
            r = price_by_route[(cslug, cpath)]
            total += float(r["price_usd"])
            legs.append(
                f"""<li><a href="https://{cslug}.verdictrow.com"><code>{html.escape(cpath)}</code></a>
 — {html.escape(r.get('price_display',''))} at {html.escape(cslug)}</li>""")
        bundle_cards.append(f"""<article class="stall-card">
<h3>{html.escape(name)} — ${total:.3f} total</h3>
<p class="job">{html.escape(why)}</p>
<ul>{''.join(legs)}</ul>
<div class="meta"><span>Offer copy only · no bundle payment, no discount — each leg keeps its listed price and its own 402</span></div>
</article>""")

    def bundle_total(comps):
        return sum(float(price_by_route[c]["price_usd"]) for c in comps)

    catalogue = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Verdict Row — the x402 fleet catalogue ({total_routes} priced routes)</title>
<meta name="description" content="The full Verdict Row fleet catalogue: {total_routes} priced x402 routes across five stalls on Base, with mini-bundles (every total under five dollars), watch subscriptions and a public delivery-proof page.">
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

<h2>Mini-bundles — every total under five dollars</h2>
<p>Small named sets of routes that buyers use together. A bundle is offer
copy with deep links, not a payment: there is no bundle price and no
discount — each leg is bought at its own stall, at its listed price,
through its own 402. (The fleet's prepaid pass and entitlement products
were pulled from this catalogue on 2026-12-08 by owner direction; every
offer on this page is under five dollars.)</p>
<div class="stall-grid">
{''.join(bundle_cards)}
</div>

<h2>Watch subscriptions</h2>
<p>Watching a contract, a wallet's approvals, or a token verdict on a
loop? One subscription buys 10 scheduled checks for
{html.escape(price_by_route[WATCH_SUB_ROUTE].get('price_display',''))} —
see the <a href="watch/">watch subscriptions page</a> for the one-shot
watch routes it covers.</p>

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
    top_route_rows = "".join(
        f"<tr><td>{html.escape(t['service'])}</td><td><code>{html.escape(t['route'])}</code></td>"
        f"<td>{t['calls']}</td><td>{t['distinct_buyers']}</td>"
        f"<td>${t['revenue_usd']:.3f}</td></tr>"
        for t in repeat_section["top_routes_by_organic_revenue"])
    repeat_payer_rows = "".join(
        f"<tr><td>{html.escape(p['payer_truncated'])}</td><td>{p['calls']}</td>"
        f"<td>{p['distinct_routes']}</td><td>${p['revenue_usd']:.3f}</td>"
        f"<td>{html.escape(p['first_seen'][:10])}</td><td>{html.escape(p['last_seen'][:10])}</td></tr>"
        for p in repeat_section["repeat_payers"])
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
(<code>{trunc_wallet(cfg['agent_wallet'])}</code>, used for self-seeds and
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

<h2>Repeat buyers (organic)</h2>
<p>The fleet's repeat business, counted on the <strong>organic</strong>
definition — the repeat-buyer radar's own: verified deliveries excluding
the fleet's agent wallet (self-seeds and tests are not buyers), the
pay-to wallet, a known dust sender, all <code>fleet-pass:</code> prepaid
debits, and the Settled scout
(<code>{repeat_section['settled_scout_labelled']}</code>,
{repeat_section['settled_scout_calls_excluded']} calls excluded and
labelled here rather than counted: those were seller-requested,
comped test purchases, not organic buyers).</p>
<div class="stat-strip">
  <div class="stat"><span class="num">{repeat_section['organic_calls']}</span><span class="lbl">Organic external calls</span></div>
  <div class="stat"><span class="num">${repeat_section['organic_revenue_usd']:.3f}</span><span class="lbl">Organic revenue (USDC)</span></div>
  <div class="stat"><span class="num">{repeat_section['unique_external_payers']}</span><span class="lbl">Unique external payers</span></div>
  <div class="stat"><span class="num">{repeat_section['repeat_payer_count']}</span><span class="lbl">Repeat payers (2+ calls)</span></div>
</div>

<h3>Top routes by organic revenue</h3>
<table>
<tr><th>Stall</th><th>Route</th><th>Organic calls</th><th>Distinct buyers</th><th>Organic revenue</th></tr>
{top_route_rows}
</table>

<h3>Repeat payers</h3>
<table>
<tr><th>Payer (truncated)</th><th>Calls</th><th>Distinct routes</th><th>Paid (USDC)</th><th>First seen</th><th>Last seen</th></tr>
{repeat_payer_rows}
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

    # ---- watch page (Round 3 item 14, site half) ----
    sub_r = price_by_route[WATCH_SUB_ROUTE]
    sub_price = float(sub_r["price_usd"])
    oneshot_rows = []
    per_check = None
    for (oslug, opath) in WATCH_ONESHOTS:
        r = price_by_route[(oslug, opath)]
        if per_check is None:
            per_check = float(r["price_usd"])
        oneshot_rows.append(
            f"""<tr><td>{html.escape(oslug)}</td>
<td><a href="https://{oslug}.verdictrow.com"><code>{html.escape(opath)}</code></a></td>
<td>{html.escape(r.get('price_display',''))}</td>
<td>{html.escape((r.get('description') or '').strip()[:160])}</td></tr>""")
    checks = int(round(sub_price / per_check)) if per_check else 0
    watch_page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Verdict Row — watch subscriptions ({html.escape(sub_r.get('price_display',''))} for {checks} checks)</title>
<meta name="description" content="Verdict Row watch subscriptions: {checks} scheduled checks of one contract, approval or verdict watch target for {html.escape(sub_r.get('price_display',''))}, across the stalls that support them.">
<link rel="stylesheet" href="../assets/style.css">
</head>
<body>
{header("../")}
<section class="hero">
  <p class="kicker">Verdict Row · Watch subscriptions</p>
  <h1>Stop paying per check.<br>Subscribe to the watch.</h1>
  <p class="lede">The fleet's watch one-shots answer "has it changed?"
  for one contract, one wallet's approvals, or one token verdict —
  at {html.escape(price_by_route[WATCH_ONESHOTS[0]].get('price_display',''))} a call. The watch
  subscription (sold by StallRow) buys <strong>{checks} scheduled
  checks of one target for {html.escape(sub_r.get('price_display',''))}</strong> — the same
  per-check price, prepaid once: the first check sets a free silent
  baseline, each later check consumes one credit, and only a CHANGED
  check delivers a delta (to your webhook, or readable on the free
  status read). Subscriptions expire 90 days after purchase. Page
  generated {gen_date} from the route registry.</p>
  <div class="cta-row">
    <a class="btn" href="https://stall-row.verdictrow.com">Buy at StallRow — POST <code>/v1/watch-subscription</code></a>
    <a class="btn ghost" href="../">Back to the catalogue</a>
  </div>
</section>

<h2>The one-shot watch routes a subscription covers</h2>
<table>
<tr><th>Stall</th><th>Route (POST)</th><th>One-shot price</th><th>What it watches</th></tr>
{''.join(oneshot_rows)}
</table>
<p class="muted">The subscription's engines are these stalls' own watch
handlers, called through the fleet's internal paths — a subscription
check is a watch call: same engine, same baseline store, same delta
shape. The one-shot routes stay available pay-per-call for anyone who
does not want a subscription.</p>
{footer("../")}
</body>
</html>
"""

    out = Path(a.out)
    (out / "index.html").write_text(catalogue)
    (out / "proof").mkdir(exist_ok=True)
    (out / "proof" / "index.html").write_text(proof_page)
    (out / "proof" / "proof.json").write_text(json.dumps(proof, indent=2) + "\n")
    (out / "watch").mkdir(exist_ok=True)
    (out / "watch" / "index.html").write_text(watch_page)
    print(json.dumps({"routes": total_routes, "registry_routes": registry_routes, **proof}, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
