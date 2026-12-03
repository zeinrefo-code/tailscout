"""TailScout agent: screens new + trending Solana pools from the CoinGecko
onchain API, scores them, and writes a grounded brief (Markdown + JSON).

Usage:
    python3 -m tailscout scan [--limit N] [--out DIR]
    python3 -m tailscout snapshot   # writes docs/data/snapshot.json for the dashboard

Read-only: the agent never signs, sends or pays anything. It only reads
public market/onchain data.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .brief import build_report, render_markdown, report_json
from .client import CoinGeckoClient
from .scoring import metrics_from_pool, score_pool

ROOT = Path(__file__).resolve().parent.parent


def run_scan(limit: int) -> dict:
    from .client import ApiError

    client = CoinGeckoClient()
    seen: dict[str, dict] = {}
    feeds_ok = []
    for feed_name, fetch in (("new_pools", client.new_pools), ("trending_pools", client.trending_pools)):
        try:
            for pool in fetch():
                addr = (pool.get("attributes") or {}).get("address")
                if addr and addr not in seen:
                    seen[addr] = pool
            feeds_ok.append(feed_name)
        except ApiError:
            continue  # partial data beats a crash; the brief reports what was screened
    if not seen:
        raise RuntimeError("no pool data could be fetched from CoinGecko or GeckoTerminal")
    pools = list(seen.values())[:limit]
    scored = []
    for pool in pools:
        m = metrics_from_pool(pool)
        if client.has_key and m.base_token_address:
            info = client.token_info(m.base_token_address)
            if info and info.get("gt_score") is not None:
                m.gt_score = float(info["gt_score"])
        scored.append((m, score_pool(m)))
    scored.sort(key=lambda pair: pair[1].score, reverse=True)
    return build_report(scored, source=client.last_source or "coingecko", used_key=client.has_key)


def cmd_scan(args) -> int:
    report = run_scan(args.limit)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "brief.md").write_text(render_markdown(report), encoding="utf-8")
    (out / "latest.json").write_text(report_json(report), encoding="utf-8")
    c = report["counts"]
    print(f"TailScout: screened {report['pools_screened']} pools — SCOUT {c['SCOUT']} / WATCH {c['WATCH']} / AVOID {c['AVOID']}")
    print(f"Brief: {out / 'brief.md'}")
    return 0


def cmd_snapshot(args) -> int:
    report = run_scan(args.limit)
    target = ROOT / "docs" / "data" / "snapshot.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report_json(report), encoding="utf-8")
    print(f"Snapshot written: {target}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="tailscout", description="Solana long-tail pool scout agent (read-only, CoinGecko API)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_scan = sub.add_parser("scan", help="screen new + trending Solana pools and write a brief")
    p_scan.add_argument("--limit", type=int, default=int(os.environ.get("TAILSCOUT_LIMIT", "40")))
    p_scan.add_argument("--out", default=str(ROOT / "output"))
    p_scan.set_defaults(fn=cmd_scan)
    p_snap = sub.add_parser("snapshot", help="run a scan and save it as the dashboard snapshot")
    p_snap.add_argument("--limit", type=int, default=40)
    p_snap.set_defaults(fn=cmd_snapshot)
    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
