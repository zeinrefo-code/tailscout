"""Scoring tests — run with: python3 -m unittest discover -s tests -v"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tailscout.scoring import PoolMetrics, metrics_from_pool, score_pool


def make_metrics(**overrides) -> PoolMetrics:
    base = dict(
        pool_address="PoolAddr111",
        name="TEST / SOL",
        base_symbol="TEST",
        base_token_address="TokenAddr111",
        dex="raydium",
        price_usd=0.001,
        liquidity_usd=120_000,
        fdv_usd=900_000,
        volume_h24=60_000,
        buys_h24=300,
        sells_h24=200,
        price_change_h1=5.0,
        price_change_h24=12.0,
        age_hours=30.0,
        gt_score=None,
    )
    base.update(overrides)
    return PoolMetrics(**base)


class TestScoring(unittest.TestCase):
    def test_healthy_pool_scouts(self):
        r = score_pool(make_metrics())
        self.assertEqual(r.verdict, "SCOUT")
        self.assertGreaterEqual(r.score, 70)
        self.assertTrue(any("deep for a long-tail pool" in p for p in r.positives))

    def test_thin_liquidity_brand_new_avoids(self):
        r = score_pool(make_metrics(liquidity_usd=800, age_hours=0.2, fdv_usd=2_000_000))
        self.assertEqual(r.verdict, "AVOID")
        self.assertTrue(any("extremely thin" in f for f in r.flags))
        self.assertTrue(any("minutes ago" in f for f in r.flags))

    def test_sell_pressure_flagged_with_numbers(self):
        r = score_pool(make_metrics(buys_h24=100, sells_h24=400))
        self.assertTrue(any("400 sells vs 100 buys" in f for f in r.flags))

    def test_fdv_far_above_liquidity_flagged(self):
        r = score_pool(make_metrics(liquidity_usd=60_000, fdv_usd=9_000_000))
        self.assertTrue(any("150x" in f for f in r.flags))

    def test_parabolic_pump_flagged(self):
        r = score_pool(make_metrics(price_change_h1=850.0))
        self.assertTrue(any("parabolic" in f for f in r.flags))

    def test_gt_score_folded_in(self):
        low = score_pool(make_metrics(gt_score=12.0))
        high = score_pool(make_metrics(gt_score=88.0))
        self.assertLess(low.score, high.score)

    def test_score_clamped(self):
        r = score_pool(
            make_metrics(
                liquidity_usd=100,
                age_hours=0.1,
                buys_h24=10,
                sells_h24=900,
                fdv_usd=50_000_000,
                price_change_h1=900.0,
                price_change_h24=-95.0,
                gt_score=1.0,
            )
        )
        self.assertGreaterEqual(r.score, 0)
        self.assertEqual(r.verdict, "AVOID")

    def test_metrics_from_pool_payload(self):
        payload = {
            "id": "solana_PoolX",
            "attributes": {
                "address": "PoolX",
                "name": "ABC / SOL",
                "base_token_price_usd": "0.5",
                "reserve_in_usd": "25000.5",
                "fdv_usd": "400000",
                "volume_usd": {"h24": "8000"},
                "transactions": {"h24": {"buys": 40, "sells": 25}},
                "price_change_percentage": {"h1": "3.5", "h24": "-10"},
                "pool_created_at": "2026-12-03T00:00:00Z",
            },
            "relationships": {
                "base_token": {"data": {"id": "solana_TokenABC"}},
                "dex": {"data": {"id": "pump-fun"}},
            },
        }
        m = metrics_from_pool(payload)
        self.assertEqual(m.base_symbol, "ABC")
        self.assertEqual(m.base_token_address, "TokenABC")
        self.assertEqual(m.dex, "pump-fun")
        self.assertAlmostEqual(m.liquidity_usd, 25000.5)
        self.assertEqual(m.buys_h24, 40)
        self.assertIsNotNone(m.age_hours)


if __name__ == "__main__":
    unittest.main()
