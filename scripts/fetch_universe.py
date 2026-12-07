"""Universe fetch (CoinGecko Pro API via the registered connector credential).

Builds the backtest universe the concept needs: live Solana pools AND
pools that are dead today but traded for weeks/months first — the pools
most backtesters silently drop.

Discovery:
- Live candidates: trending pools + top pool pages (high reserve).
- Dead candidates: deep pool pages (reserve-ascending tail), filtered to
  pools created before 2026-10-01 so they had time to live and die.

A pool is labelled dead when it is drained (reserve <= $1) or silent
(no candles in the last 30 days despite being created > 60 days ago).
The basis is stored per pool (`dead_basis`) so the label is auditable.

Credentials: uses the Muse custom-connector surrogate flow when
available (same mechanism as the connector helper), else the
COINGECKO_API_KEY environment variable, else the keyless public API
(180-day history limit). Snapshots never contain credentials.

Usage: .venv/bin/python scripts/fetch_universe.py
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from deadpool.data.cache import save_snapshot
from deadpool.engine.backtest import PoolSeries, run_backtest
from deadpool.engine.costs import CostModel
from deadpool.engine.strategies import StrategyConfig

PRO_BASE = "https://pro-api.coingecko.com/api/v3"
PUBLIC_BASE = "https://api.geckoterminal.com/api/v2"
NOW = datetime.now(timezone.utc)
DEAD_CREATED_BEFORE = "2026-10-01"
MIN_CANDLES = 30

_use_pro = False
try:
    sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
    from dynamic_credentials import add_surrogate_to_request, read_json_response

    _use_pro = True
except Exception:  # noqa: BLE001
    read_json_response = None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):  # noqa: ANN002, ANN202
        raise RuntimeError("redirect refused, verify the endpoint")


def _get(path: str) -> dict:
    if _use_pro:
        url = PRO_BASE + path
        req = urllib.request.Request(url, headers={"accept": "application/json"})
        add_surrogate_to_request(
            req, "custom.coingecko",
            allowed_hosts=["pro-api.coingecko.com", "api.coingecko.com"],
        )
        with urllib.request.build_opener(_NoRedirect()).open(req, timeout=60) as r:
            return read_json_response(r)
    key = os.environ.get("COINGECKO_API_KEY")
    if key:
        url = PRO_BASE + path
        req = urllib.request.Request(
            url, headers={"accept": "application/json", "x-cg-pro-api-key": key}
        )
    else:
        url = PUBLIC_BASE + path
        req = urllib.request.Request(
            url, headers={"accept": "application/json", "User-Agent": "deadpool-backtester/0.2"}
        )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _ohlcv(address: str) -> list[list[float]]:
    data = _get(f"/onchain/networks/solana/pools/{address}/ohlcv/day?aggregate=1&limit=180")
    candles = data["data"]["attributes"]["ohlcv_list"]
    if len(candles) >= 180:
        earliest = min(c[0] for c in candles)
        try:
            more = _get(
                f"/onchain/networks/solana/pools/{address}/ohlcv/day"
                f"?aggregate=1&limit=180&before_timestamp={earliest}"
            )["data"]["attributes"]["ohlcv_list"]
            candles = more + candles
        except Exception:  # noqa: BLE001 - extra history is a bonus, not a requirement
            pass
    return sorted(candles, key=lambda c: c[0])


def _classify(attrs: dict, candles: list[list[float]]) -> tuple[bool, str]:
    """Dead = the candle evidence says trading stopped, not just a low
    reserve reading. CoinGecko reports reserve_in_usd = 0 for some very
    active pools (untracked DEXes), so reserve alone must never label a
    pool dead: it needs corroborating silence in the candles."""
    if not candles:
        return False, ""
    reserve = float(attrs.get("reserve_in_usd") or 0)
    last_ts = datetime.fromtimestamp(candles[-1][0], tz=timezone.utc)
    days_silent = (NOW - last_ts).days
    vol_last14 = sum(c[5] for c in candles[-14:])
    if days_silent >= 21:
        return True, f"silent {days_silent}d (last candle {last_ts.date()})"
    if reserve <= 1.0 and vol_last14 < 100:
        return True, f"drained (reserve ${reserve:.2f}, last-14d volume ${vol_last14:,.0f})"
    return False, ""


def main() -> None:
    candidates: dict[str, dict] = {}

    trending = _get("/onchain/networks/solana/trending_pools?page=1")["data"]
    for p in trending[:10]:
        candidates[p["attributes"]["address"]] = p["attributes"]
    for page in (1, 2):
        for p in _get(f"/onchain/networks/solana/pools?page={page}")["data"]:
            candidates.setdefault(p["attributes"]["address"], p["attributes"])
    print(f"live candidates: {len(candidates)}")

    # Dead candidates live deep in the reserve-sorted pool list. Reserve
    # is NOT used as a filter here (it is unreliable in both directions);
    # age is. Candle evidence decides the label later, in _classify.
    dead_seen = 0
    for page in range(30, 121):
        if dead_seen >= 150:
            break
        try:
            rows = _get(f"/onchain/networks/solana/pools?page={page}")["data"]
        except Exception as exc:  # noqa: BLE001
            print(f"page {page}: {exc}", file=sys.stderr)
            break
        for p in rows:
            a = p["attributes"]
            created = a.get("pool_created_at") or ""
            if created and created < DEAD_CREATED_BEFORE and a["address"] not in candidates:
                candidates[a["address"]] = a
                dead_seen += 1
        time.sleep(0.2)
    print(f"dead candidates added: {dead_seen}; total candidates: {len(candidates)}")

    pools: list[PoolSeries] = []
    snapshot_pools = []
    for addr, attrs in candidates.items():
        try:
            candles = _ohlcv(addr)
        except Exception as exc:  # noqa: BLE001
            print(f"skip {addr[:8]}…: {exc}", file=sys.stderr)
            continue
        if len(candles) < MIN_CANDLES:
            continue
        dead, basis = _classify(attrs, candles)
        reserve = float(attrs.get("reserve_in_usd") or 0)
        name = attrs.get("name", addr)
        pools.append(PoolSeries(address=addr, candles=candles, reserve_usd=reserve, dead=dead))
        snapshot_pools.append(
            {"address": addr, "name": name, "reserve_in_usd": reserve,
             "dead": dead, "dead_basis": basis, "candles": candles}
        )
        print(f"{name} ({addr[:8]}…): {len(candles)} candles, reserve ${reserve:,.2f}, dead={dead} {basis}")
        time.sleep(0.15)

    n_dead = sum(1 for p in pools if p.dead)
    print(f"\nuniverse: {len(pools)} pools ({n_dead} dead, {len(pools) - n_dead} live)")

    result = run_backtest(
        pools,
        StrategyConfig(name="momentum_breakout", lookback=10, stop_loss_pct=0.20,
                       max_holding_days=14),
        CostModel(),
    )
    path = save_snapshot(
        "universe-2026-12-07-v2",
        {"fetched_at": NOW.isoformat(), "pools": snapshot_pools,
         "summary": result.summary},
    )
    print(f"snapshot: {path}")
    print(json.dumps(result.summary, indent=2))


if __name__ == "__main__":
    main()
