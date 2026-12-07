"""Dead-pool discovery, round 2: wider DEX scan + balanced v4 universe.

Round 1 (fetch_dead.py) proved the route but yielded only 2 dead pools:
the creation window was narrow and two DEXes are not enough. This round
scans pumpswap, raydium, orca and meteora deeper, over a wider creation
window (2026-03-01..2026-10-15).

The v4 universe then balances the demo: ALL confirmed dead pools plus a
fixed-seed random sample of 60 live pools from the v2 snapshot (sampling
disclosed in the snapshot metadata). The comparison stays honest: the
live sample is random, the dead set is exhaustive for the scan.

Usage: .venv/bin/python scripts/fetch_dead2.py
"""

from __future__ import annotations

import importlib.util
import json
import random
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

CREATED_MIN, CREATED_MAX = "2026-03-01", "2026-10-15"
MIN_CANDLES = 30
MAX_OHLCV = 260
LIVE_SAMPLE = 60
SEED = 20261207
SNAP = ROOT / "data" / "snapshots"


def main() -> None:
    v3 = json.loads((SNAP / "universe-2026-12-07-v3-e42278cf3724.json").read_text(encoding="utf-8"))
    v2 = json.loads((SNAP / "universe-2026-12-07-v2-dedae872685d.json").read_text(encoding="utf-8"))
    known_dead = [p for p in v3["pools"] if p["dead"]]
    known_addrs = {p["address"] for p in v3["pools"]}
    print(f"already confirmed dead: {len(known_dead)}")

    candidates: dict[str, dict] = {}
    for dex, pages in (("pumpswap", range(3, 81)), ("raydium", range(10, 81)),
                       ("orca", range(10, 61)), ("meteora", range(10, 61))):
        for page in pages:
            try:
                rows = fu._get(f"/onchain/networks/solana/dexes/{dex}/pools?page={page}")["data"]
            except Exception as exc:  # noqa: BLE001
                print(f"{dex} page {page}: {exc}", file=sys.stderr)
                break
            for p in rows:
                a = p["attributes"]
                created = a.get("pool_created_at") or ""
                if CREATED_MIN <= created < CREATED_MAX and a["address"] not in candidates \
                        and a["address"] not in known_addrs:
                    candidates[a["address"]] = a
            time.sleep(0.2)
        print(f"after {dex}: {len(candidates)} new candidates")

    new_dead = []
    checked = 0
    for addr, attrs in candidates.items():
        if checked >= MAX_OHLCV:
            break
        checked += 1
        try:
            candles = fu._ohlcv(addr)
        except Exception:  # noqa: BLE001 - skip silently, volume is high
            continue
        if len(candles) < MIN_CANDLES:
            continue
        dead, basis = fu._classify(attrs, candles)
        if not dead:
            continue
        reserve = float(attrs.get("reserve_in_usd") or 0)
        new_dead.append(
            {"address": addr, "name": attrs.get("name", addr), "reserve_in_usd": reserve,
             "dead": True, "dead_basis": basis, "candles": candles}
        )
        print(f"DEAD {attrs.get('name')} ({addr[:8]}…): {len(candles)} candles — {basis}")
        time.sleep(0.15)
    print(f"\nnew dead: {len(new_dead)} (checked {checked})")

    all_dead = known_dead + new_dead
    live_all = [p for p in v2["pools"] if not p["dead"]]
    rng = random.Random(SEED)
    live_sample = rng.sample(live_all, min(LIVE_SAMPLE, len(live_all)))
    universe = live_sample + all_dead
    print(f"v4 universe: {len(universe)} pools ({len(all_dead)} dead, {len(live_sample)} live sampled from {len(live_all)})")

    series = [
        PoolSeries(address=p["address"], candles=p["candles"],
                   reserve_usd=p["reserve_in_usd"], dead=p["dead"])
        for p in universe
    ]
    result = run_backtest(
        series,
        StrategyConfig(name="momentum_breakout", lookback=10, stop_loss_pct=0.20,
                       max_holding_days=14),
        CostModel(),
    )
    path = save_snapshot(
        "universe-2026-12-07-v4",
        {"fetched_at": v2["fetched_at"], "pools": universe, "summary": result.summary,
         "universe_note": f"All {len(all_dead)} confirmed-dead pools from DEX scans "
                          f"(pumpswap/raydium/orca/meteora, created 2026-03-01..2026-10-15) "
                          f"+ random sample (seed {SEED}) of {len(live_sample)} live pools "
                          f"from a {len(live_all)}-pool live universe."},
    )
    print(f"snapshot: {path}")
    print(json.dumps(result.summary, indent=2))


if __name__ == "__main__":
    main()
