"""Risk scoring for Solana long-tail pools.

Pure functions, no I/O. Every flag and positive is generated together with
the actual number that triggered it, so the agent's brief is grounded:
a judge (or user) can trace each claim back to the API payload.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class PoolMetrics:
    pool_address: str
    name: str
    base_symbol: str
    base_token_address: str | None
    dex: str | None
    price_usd: float | None
    liquidity_usd: float
    fdv_usd: float | None
    volume_h24: float
    buys_h24: int
    sells_h24: int
    price_change_h1: float | None
    price_change_h24: float | None
    age_hours: float | None
    gt_score: float | None = None


@dataclass
class ScoreResult:
    score: int
    verdict: str  # SCOUT | WATCH | AVOID
    flags: list[str] = field(default_factory=list)
    positives: list[str] = field(default_factory=list)


def _f(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _fmt_usd(v: float) -> str:
    if v >= 1_000_000:
        return f"${v / 1_000_000:.2f}M"
    if v >= 1_000:
        return f"${v / 1_000:.1f}k"
    return f"${v:.0f}"


def metrics_from_pool(pool: dict, gt_score: float | None = None) -> PoolMetrics:
    a = pool.get("attributes") or {}
    tx = (a.get("transactions") or {}).get("h24") or {}
    pc = a.get("price_change_percentage") or {}
    created = a.get("pool_created_at")
    age_hours = None
    if created:
        try:
            ts = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
            age_hours = (datetime.now(timezone.utc) - ts).total_seconds() / 3600.0
        except ValueError:
            age_hours = None
    name = a.get("name") or "?"
    base_symbol = name.split("/")[0].strip() if "/" in name else name
    rel = (pool.get("relationships") or {})
    base_id = ((rel.get("base_token") or {}).get("data") or {}).get("id") or ""
    dex_id = ((rel.get("dex") or {}).get("data") or {}).get("id")
    return PoolMetrics(
        pool_address=a.get("address") or pool.get("id", "").split("_", 1)[-1],
        name=name,
        base_symbol=base_symbol,
        base_token_address=base_id.split("_", 1)[1] if "_" in base_id else None,
        dex=dex_id,
        price_usd=_f(a.get("base_token_price_usd")) or None,
        liquidity_usd=_f(a.get("reserve_in_usd")),
        fdv_usd=_f(a.get("fdv_usd")) or None,
        volume_h24=_f((a.get("volume_usd") or {}).get("h24")),
        buys_h24=int(_f(tx.get("buys"))),
        sells_h24=int(_f(tx.get("sells"))),
        price_change_h1=_f(pc.get("h1")) if pc.get("h1") is not None else None,
        price_change_h24=_f(pc.get("h24")) if pc.get("h24") is not None else None,
        age_hours=age_hours,
        gt_score=gt_score,
    )


def score_pool(m: PoolMetrics) -> ScoreResult:
    score = 100
    flags: list[str] = []
    positives: list[str] = []

    liq = m.liquidity_usd
    if liq < 2_000:
        score -= 45
        flags.append(f"Liquidity is only {_fmt_usd(liq)} — extremely thin; a normal sell can drain the pool")
    elif liq < 10_000:
        score -= 25
        flags.append(f"Thin liquidity: {_fmt_usd(liq)} in reserve")
    elif liq < 50_000:
        score -= 10
        flags.append(f"Modest liquidity: {_fmt_usd(liq)} in reserve")
    else:
        positives.append(f"Liquidity {_fmt_usd(liq)} — deep for a long-tail pool")

    if m.age_hours is not None:
        if m.age_hours < 0.5:
            score -= 15
            flags.append(f"Pool created {m.age_hours * 60:.0f} minutes ago — zero track record")
        elif m.age_hours < 6:
            score -= 5
            flags.append(f"Pool is only {m.age_hours:.1f} hours old")
        elif m.age_hours >= 24:
            positives.append(f"Pool age {m.age_hours / 24:.1f} days — survived its first day")

    total_tx = m.buys_h24 + m.sells_h24
    if total_tx >= 20 and m.sells_h24 > m.buys_h24 * 1.5:
        score -= 20
        flags.append(f"Sell pressure: {m.sells_h24} sells vs {m.buys_h24} buys in 24h")
    elif total_tx >= 20 and m.buys_h24 > m.sells_h24 * 1.5:
        positives.append(f"Buy pressure: {m.buys_h24} buys vs {m.sells_h24} sells in 24h")

    if m.fdv_usd and liq > 0:
        ratio = m.fdv_usd / liq
        if ratio > 100:
            score -= 20
            flags.append(f"FDV {_fmt_usd(m.fdv_usd)} is {ratio:.0f}x the {_fmt_usd(liq)} liquidity — price rests on very little real depth")
        elif ratio > 30:
            score -= 10
            flags.append(f"FDV/liquidity ratio is {ratio:.0f}x")

    if liq > 0:
        turnover = m.volume_h24 / liq
        if turnover > 20 and liq < 25_000:
            score -= 10
            flags.append(f"24h volume is {turnover:.0f}x the liquidity on a thin pool — possible wash activity")

    if m.price_change_h1 is not None and m.price_change_h1 > 300:
        score -= 15
        flags.append(f"Price +{m.price_change_h1:.0f}% in 1h — parabolic; chasing here is high-risk")
    if m.price_change_h24 is not None and m.price_change_h24 < -80:
        score -= 15
        flags.append(f"Price {m.price_change_h24:.0f}% in 24h — collapsing")

    if m.gt_score is not None:
        if m.gt_score < 30:
            score -= 15
            flags.append(f"CoinGecko GT Score is low: {m.gt_score:.0f}/100")
        elif m.gt_score >= 70:
            positives.append(f"CoinGecko GT Score {m.gt_score:.0f}/100")

    score = max(0, min(100, score))
    verdict = "SCOUT" if score >= 70 else ("WATCH" if score >= 45 else "AVOID")
    return ScoreResult(score=score, verdict=verdict, flags=flags, positives=positives)
