# 🐕 TailScout — Solana Long-Tail Pool Scout Agent

**Long Tail hackathon (CoinGecko API × Superteam) · AI Agents track**

TailScout is a read-only research agent that watches Solana's long tail so a human doesn't have to.
Every run it pulls the newest and trending Solana pools from the **CoinGecko onchain API**, scores each
pool's risk with a transparent rule set, and writes a short brief in which **every claim carries the
number that triggered it** — nothing is invented, and every verdict can be traced back to the API payload.

Most brand-new Solana pools are traps: thin liquidity, dump pressure, FDVs floating on almost no real
depth. TailScout's job is to say so, with receipts — and to surface the few pools that pass a basic
screen for a closer human look.

> Research only — not financial advice. A SCOUT verdict means "passed this screen", never "safe to buy".
> The agent is read-only: it never signs, sends, swaps or pays anything.

## Live demo

- **Dashboard:** https://zeinrefo-code.github.io/tailscout/ — screens live pools in your browser
  (same scoring as the agent) and falls back to the latest agent snapshot if the live API is busy.
- **Sample brief from a real run:** [examples/sample-brief.md](examples/sample-brief.md)

## Quick start

Requires Python 3.10+ (standard library only — no dependencies to install).

```bash
git clone https://github.com/zeinrefo-code/tailscout.git
cd tailscout

# Screen new + trending Solana pools and write a brief
python3 -m tailscout scan --limit 30
# -> output/brief.md (human-readable) and output/latest.json (machine-readable)

# Run the test suite
python3 -m unittest discover -s tests -v

# Refresh the dashboard snapshot with a fresh agent run
python3 -m tailscout snapshot
```

No API key is needed for the pool screens: the CoinGecko onchain *list* endpoints work on the public
tier (with a GeckoTerminal public-API fallback if CoinGecko rate-limits). If you have a CoinGecko key,
TailScout additionally enriches each candidate with Token Info (GT Score):

```bash
cp .env.example .env   # then fill in one of the keys, and: set -a; source .env; set +a
```

## How CoinGecko API is used

CoinGecko API data is the core of the product — the agent does nothing without it:

| Endpoint (CoinGecko onchain API) | What TailScout does with it |
| --- | --- |
| `GET /onchain/networks/solana/new_pools` | Discovers pools created minutes ago — the raw long tail |
| `GET /onchain/networks/solana/trending_pools` | Adds pools with surging activity right now |
| `GET /onchain/networks/solana/tokens/{address}/info` *(key only)* | Token Info incl. GT Score, folded into the risk score |
| GeckoTerminal public API (`api.geckoterminal.com/api/v2`) | Same CoinGecko onchain dataset; used only as a fallback when the public CoinGecko tier rate-limits |

From each pool payload the agent reads: reserve (liquidity), FDV, 24h volume, 24h buys/sells,
price-change percentages (1h/24h) and pool creation time. The scoring rules (see `tailscout/scoring.py`):

- Liquidity below $2k / $10k / $50k → −45 / −25 / −10 (thin pools can be drained by one sell)
- Pool younger than 30 min / 6 h → −15 / −5 (no track record)
- Sells > 1.5× buys over 24h (≥20 tx) → −20 (sell pressure)
- FDV > 100× / 30× the liquidity → −20 / −10 (price resting on no depth)
- 24h volume > 20× liquidity on a thin pool → −10 (possible wash activity)
- Price +300% in 1h → −15 (parabolic); −80% in 24h → −15 (collapsing)
- GT Score < 30 → −15 when Token Info is available

Verdicts: **SCOUT ≥ 70** (passed the screen) · **WATCH 45–69** · **AVOID < 45**.
The brief and the JSON output keep the raw metrics next to every verdict, and the dashboard in `docs/`
re-implements the identical rules in JavaScript against the live API.

## How Solana is used

TailScout is built entirely on **Solana onchain data**: every pool, token and trade figure it screens
is a Solana DEX pool (Raydium, Pump.fun, Meteora, Orca, …) served by the CoinGecko onchain API under
network id `solana`. The agent monitors the chain continuously and read-only — it observes Solana
activity; it does not transact on it. That is deliberate: a research/monitoring agent that can explain
itself is more trustworthy than one that also moves money.

## Project layout

```
tailscout/
  client.py    CoinGecko onchain client (public tier + optional key, GT fallback, retries)
  scoring.py   Pure, tested risk-scoring rules — every flag carries its number
  brief.py     Markdown brief + JSON report rendering
  __main__.py  CLI: `scan` and `snapshot` commands
docs/          Static dashboard (GitHub Pages): live in-browser screening + snapshot fallback
tests/         Unit tests for the scoring rules and payload parsing
examples/      A brief produced by a real run
```

## Screenshots

1. **Live dashboard** — open https://zeinrefo-code.github.io/tailscout/ (cards show score, verdict and reasons per pool).
2. **Agent brief** — see [examples/sample-brief.md](examples/sample-brief.md) for real output, e.g. a pool
   dropped with *"Liquidity is only $515 — extremely thin; a normal sell can drain the pool"*.
3. **Terminal run** — `python3 -m tailscout scan --limit 30` prints
   `TailScout: screened 30 pools — SCOUT 12 / WATCH 9 / AVOID 9` and writes the brief.

## Built for the hackathon

This project was built from scratch during the Long Tail build window (from 1 Dec 2026) for the
AI Agents track. Data: [CoinGecko API](https://www.coingecko.com/en/api).
