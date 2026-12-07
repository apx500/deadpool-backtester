"""Dead-pool discovery via DEX-filtered pool lists.

The global pool list is reserve-sorted, so its reachable pages are all
live. Per-DEX lists (pumpswap, raydium) are small enough universes that
deep pages reach the graveyard: pools created months ago that traded
for weeks and then stopped. Candle evidence (fetch_universe._classify)
decides the dead label; this script only supplies candidates.

Merges confirmed-dead pools into the v2 universe snapshot, re-runs the
backtest with the same strategy/cost config, and saves a v3 snapshot.

Usage: .venv/bin/python scripts/fetch_dead.py
"""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from deadpool.data.cache import save_snapshot
from deadpool.engine.backtest import PoolSeries, run_backtest
from deadpool.engine.costs import CostModel
from deadpool.engine.strategies import StrategyConfig

spec = importlib.util.spec_from_file_location("fetch_universe", ROOT / "scripts" / "fetch_universe.py")
fu = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fu)

CREATED_MIN, CREATED_MAX = "2026-05-01", "2026-10-15"
MIN_CANDLES = 30
MAX_OHLCV = 140
V2_SNAPSHOT = ROOT / "data" / "snapshots" / "universe-2026-12-07-v2-dedae872685d.json"


def main() -> None:
    candidates: dict[str, dict] = {}
    for dex, pages in (("pumpswap", range(3, 61)), ("raydium", range(10, 61))):
        for page in pages:
            try:
                rows = fu._get(f"/onchain/networks/solana/dexes/{dex}/pools?page={page}")["data"]
            except Exception as exc:  # noqa: BLE001
                print(f"{dex} page {page}: {exc}", file=sys.stderr)
                break
            for p in rows:
                a = p["attributes"]
                created = a.get("pool_created_at") or ""
                if CREATED_MIN <= created < CREATED_MAX and a["address"] not in candidates:
                    candidates[a["address"]] = a
            time.sleep(0.2)
        print(f"after {dex}: {len(candidates)} candidates")

    v2 = json.loads(V2_SNAPSHOT.read_text(encoding="utf-8"))
    live_pools = v2["pools"]
    have = {p["address"] for p in live_pools}

    dead_pools = []
    checked = 0
    for addr, attrs in candidates.items():
        if checked >= MAX_OHLCV:
            break
        if addr in have:
            continue
        checked += 1
        try:
            candles = fu._ohlcv(addr)
        except Exception as exc:  # noqa: BLE001
            print(f"skip {addr[:8]}…: {exc}", file=sys.stderr)
            continue
        if len(candles) < MIN_CANDLES:
            continue
        dead, basis = fu._classify(attrs, candles)
        if not dead:
            continue
        reserve = float(attrs.get("reserve_in_usd") or 0)
        name = attrs.get("name", addr)
        dead_pools.append(
            {"address": addr, "name": name, "reserve_in_usd": reserve,
             "dead": True, "dead_basis": basis, "candles": candles}
        )
        print(f"DEAD {name} ({addr[:8]}…): {len(candles)} candles — {basis}")
        time.sleep(0.15)

    print(f"\nconfirmed dead pools: {len(dead_pools)} (checked {checked} candidates)")

    all_pools = live_pools + dead_pools
    series = [
        PoolSeries(address=p["address"], candles=p["candles"],
                   reserve_usd=p["reserve_in_usd"], dead=p["dead"])
        for p in all_pools
    ]
    result = run_backtest(
        series,
        StrategyConfig(name="momentum_breakout", lookback=10, stop_loss_pct=0.20,
                       max_holding_days=14),
        CostModel(),
    )
    path = save_snapshot(
        "universe-2026-12-07-v3",
        {"fetched_at": v2["fetched_at"], "pools": all_pools, "summary": result.summary},
    )
    print(f"snapshot: {path}")
    print(json.dumps(result.summary, indent=2))


if __name__ == "__main__":
    main()
