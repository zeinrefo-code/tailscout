"""CoinGecko onchain API client (read-only).

Primary source: CoinGecko API (https://api.coingecko.com/api/v3).
The Solana onchain *list* endpoints (new pools, trending pools) work on the
public tier without a key. Detail endpoints (pool info, token info, top
holders) need a key; when COINGECKO_API_KEY (Analyst/Pro) or
COINGECKO_DEMO_API_KEY is configured they are used automatically.

Fallback: if the CoinGecko public endpoint fails, the identical JSON:API
payload is available keyless from GeckoTerminal's public API
(https://api.geckoterminal.com/api/v2), CoinGecko's onchain data product.

No keys are ever printed or logged. Read-only GET requests only.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

CG_PUBLIC_BASE = "https://api.coingecko.com/api/v3"
CG_PRO_BASE = "https://pro-api.coingecko.com/api/v3"
GT_BASE = "https://api.geckoterminal.com/api/v2"
USER_AGENT = "TailScout/1.0 (Long Tail hackathon; read-only research agent)"


class ApiError(Exception):
    pass


def _get_json(url: str, headers: dict | None = None, timeout: int = 25) -> dict:
    req = urllib.request.Request(url, headers={"accept": "application/json", "user-agent": USER_AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ApiError(f"HTTP {e.code} for {url.split('?')[0]}") from e
    except Exception as e:  # network, JSON, timeout
        raise ApiError(f"{type(e).__name__} for {url.split('?')[0]}") from e


class CoinGeckoClient:
    """Read-only client for CoinGecko onchain (Solana) data."""

    def __init__(self) -> None:
        self.pro_key = os.environ.get("COINGECKO_API_KEY", "").strip()
        self.demo_key = os.environ.get("COINGECKO_DEMO_API_KEY", "").strip()
        self.last_source = None  # "coingecko" | "geckoterminal"
        self._pause = 1.2 if not self.pro_key else 0.15  # respect public rate limits

    # -- low level ------------------------------------------------------
    def _cg_get(self, path: str) -> dict:
        if self.pro_key:
            return _get_json(f"{CG_PRO_BASE}{path}", {"x-cg-pro-api-key": self.pro_key})
        headers = {"x-cg-demo-api-key": self.demo_key} if self.demo_key else None
        return _get_json(f"{CG_PUBLIC_BASE}{path}", headers)

    def _pools(self, kind: str) -> list[dict]:
        """Fetch a pool list ('new_pools' or 'trending_pools') for Solana."""
        path = f"/onchain/networks/solana/{kind}"
        last_err: Exception | None = None
        for attempt in range(3):
            try:
                payload = self._cg_get(path)
                self.last_source = "coingecko"
                time.sleep(self._pause)
                return payload.get("data", [])
            except ApiError as e:
                last_err = e
                time.sleep(4 * (attempt + 1))
            try:
                payload = _get_json(f"{GT_BASE}/networks/solana/{kind}")
                self.last_source = "geckoterminal"
                time.sleep(self._pause)
                return payload.get("data", [])
            except ApiError as e:
                last_err = e
                time.sleep(4 * (attempt + 1))
        raise ApiError(f"both CoinGecko and GeckoTerminal failed for {kind}: {last_err}")

    # -- public API -----------------------------------------------------
    def new_pools(self) -> list[dict]:
        return self._pools("new_pools")

    def trending_pools(self) -> list[dict]:
        return self._pools("trending_pools")

    def token_info(self, token_address: str) -> dict | None:
        """Token info incl. gt_score — needs an API key; None when unavailable."""
        if not (self.pro_key or self.demo_key):
            return None
        try:
            payload = self._cg_get(f"/onchain/networks/solana/tokens/{token_address}/info")
            time.sleep(self._pause)
            return payload.get("data", {}).get("attributes")
        except ApiError:
            return None

    @property
    def has_key(self) -> bool:
        return bool(self.pro_key or self.demo_key)


def pool_base_token_address(pool: dict) -> str | None:
    rel = (pool.get("relationships") or {}).get("base_token", {}).get("data", {})
    rid = rel.get("id") or ""
    return rid.split("_", 1)[1] if "_" in rid else None
