"""CoinGecko Onchain API fetch layer (Solana).

Stdlib-only (urllib). The API key is read from the COINGECKO_API_KEY
environment variable (or a local .env file) and sent as the
``x-cg-pro-api-key`` header to https://pro-api.coingecko.com.
The key is never logged, never written to a snapshot, and never committed.

Endpoints used:
  GET /api/v3/ping
  GET /api/v3/onchain/networks/solana/trending_pools
  GET /api/v3/onchain/networks/solana/new_pools
  GET /api/v3/onchain/networks/solana/pools/{address}/ohlcv/day

Candle format: [timestamp, open, high, low, close, volume_usd].
Live proof of all of the above: see data-proof/PROOF.md.
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

BASE = "https://pro-api.coingecko.com/api/v3"
NETWORK = "solana"


def _api_key() -> str:
    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "COINGECKO_API_KEY is not set. Copy .env.example to .env and "
            "fill in your CoinGecko Pro key (never commit .env)."
        )
    return key


def _get(path: str, params: dict | None = None) -> dict:
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={"accept": "application/json", "x-cg-pro-api-key": _api_key()},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ping() -> dict:
    return _get("/ping")


def trending_pools(page: int = 1) -> dict:
    return _get(f"/onchain/networks/{NETWORK}/trending_pools", {"page": page})


def new_pools(page: int = 1) -> dict:
    return _get(f"/onchain/networks/{NETWORK}/new_pools", {"page": page})


def pool_ohlcv(pool_address: str, days: int = 30) -> list[list[float]]:
    """Daily OHLCV candles for one Solana pool, newest first."""
    out = _get(
        f"/onchain/networks/{NETWORK}/pools/{pool_address}/ohlcv/day",
        {"aggregate": 1, "limit": days},
    )
    return out["data"]["attributes"]["ohlcv_list"]


def is_dead(pool_attributes: dict, reserve_threshold_usd: float = 1.0) -> bool:
    """A pool counts as 'dead' for the survivorship comparison when its
    current reserve is (near) zero. Threshold is a run-config value."""
    try:
        return float(pool_attributes.get("reserve_in_usd") or 0) <= reserve_threshold_usd
    except (TypeError, ValueError):
        return False
