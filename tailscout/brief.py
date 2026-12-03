"""Brief rendering: turns scored pools into a grounded research brief.

Every figure in the brief comes from the CoinGecko API payload of the same
run; the JSON output keeps the raw metrics next to each verdict so anyone
can re-check the agent's reasoning.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from .scoring import PoolMetrics, ScoreResult, _fmt_usd

DISCLAIMER = (
    "Research only — not financial advice. TailScout screens brand-new, "
    "high-risk long-tail pools; a SCOUT verdict means 'passed this screen', "
    "never 'safe to buy'."
)


def build_report(scored: list[tuple[PoolMetrics, ScoreResult]], source: str, used_key: bool) -> dict:
    now = datetime.now(timezone.utc)
    rows = []
    for m, r in scored:
        rows.append(
            {
                "pool_address": m.pool_address,
                "pair": m.name,
                "base_symbol": m.base_symbol,
                "base_token_address": m.base_token_address,
                "dex": m.dex,
                "price_usd": m.price_usd,
                "liquidity_usd": round(m.liquidity_usd, 2),
                "fdv_usd": m.fdv_usd,
                "volume_h24_usd": round(m.volume_h24, 2),
                "buys_h24": m.buys_h24,
                "sells_h24": m.sells_h24,
                "price_change_h1_pct": m.price_change_h1,
                "price_change_h24_pct": m.price_change_h24,
                "age_hours": round(m.age_hours, 2) if m.age_hours is not None else None,
                "gt_score": m.gt_score,
                "score": r.score,
                "verdict": r.verdict,
                "flags": r.flags,
                "positives": r.positives,
            }
        )
    counts = {v: sum(1 for x in rows if x["verdict"] == v) for v in ("SCOUT", "WATCH", "AVOID")}
    return {
        "generated_at": now.isoformat(),
        "agent": "TailScout",
        "data_source": f"CoinGecko API (onchain, Solana) via {source}",
        "token_info_enriched": used_key,
        "pools_screened": len(rows),
        "counts": counts,
        "results": rows,
        "disclaimer": DISCLAIMER,
    }


def render_markdown(report: dict) -> str:
    rows = report["results"]
    lines = [
        "# TailScout — Solana Long-Tail Scout Brief",
        "",
        f"_Generated {report['generated_at']} · Data: {report['data_source']} · "
        f"Pools screened: {report['pools_screened']} · "
        f"SCOUT {report['counts']['SCOUT']} / WATCH {report['counts']['WATCH']} / AVOID {report['counts']['AVOID']}_",
        "",
        "## Passed the screen (SCOUT)",
        "",
    ]
    scouts = [r for r in rows if r["verdict"] == "SCOUT"]
    if not scouts:
        lines.append("Nothing passed the screen in this run — the long tail is mostly traps, and the agent says so.")
    for r in scouts:
        lines.append(f"### {r['pair']} — score {r['score']}/100")
        lines.append(
            f"- Liquidity {_fmt_usd(r['liquidity_usd'])} · 24h volume {_fmt_usd(r['volume_h24_usd'])} · "
            f"buys/sells {r['buys_h24']}/{r['sells_h24']} · pool `{r['pool_address']}`"
        )
        for p in r["positives"]:
            lines.append(f"- ✅ {p}")
        for f in r["flags"]:
            lines.append(f"- ⚠️ {f}")
        lines.append("")
    lines += ["## Watchlist (WATCH)", ""]
    for r in [x for x in rows if x["verdict"] == "WATCH"]:
        why = "; ".join(r["flags"][:2]) if r["flags"] else "mixed signals"
        lines.append(f"- **{r['pair']}** — {r['score']}/100 — {why}")
    lines += ["", "## Dropped (AVOID)", ""]
    for r in [x for x in rows if x["verdict"] == "AVOID"]:
        why = "; ".join(r["flags"][:2]) if r["flags"] else "failed the screen"
        lines.append(f"- **{r['pair']}** — {r['score']}/100 — {why}")
    lines += [
        "",
        "## How the screen works",
        "",
        "Score starts at 100. Points come off for thin liquidity, a pool younger than a few hours, "
        "sell pressure (sells > 1.5x buys over 24h), an FDV many times larger than the liquidity, "
        "extreme volume turnover on a thin pool, parabolic 1h pumps and 24h collapses. "
        "With an API key configured, CoinGecko Token Info (GT Score) is folded in as well. "
        "SCOUT ≥ 70 · WATCH 45–69 · AVOID < 45. Every flag above carries the number that triggered it.",
        "",
        f"_{report['disclaimer']}_",
        "",
        "Data: CoinGecko API — https://www.coingecko.com/en/api",
    ]
    return "\n".join(lines) + "\n"


def report_json(report: dict) -> str:
    return json.dumps(report, indent=2)
