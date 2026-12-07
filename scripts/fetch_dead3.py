"""Dead-pool discovery, round 3: the deep tail.

Rounds 1-2 scanned DEX list pages 3-80, which are still the top of
the reserve-sorted list — pools there kept some reserve, i.e. they did
not fully die. Fully drained pools sit at the tail. This round scans
pumpswap pages 80-400 and raydium pages 80-200, and relaxes the candle
minimum for dead candidates to 20 (the strategy lookback is 10 and max
holding is 14 days, so 20 daily candles still produce valid trades).

Merges into a v5 universe: the v4 live sample (60 pools, seed fixed)
plus every confirmed dead pool found across all rounds.

Usage: .venv/bin/python scripts/fetch_dead3.py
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

CREATED_MIN, CREATED_MAX = "2026-03-01", "2026-10-15"
MIN_CANDLES_DEAD = 20
MAX_OHLCV = 300
SNAP = ROOT / "data" / "snapshots"


def main() -> None:
    v4 = json.loads((SNAP / "universe-2026-12-07-v4-fe915074eb17.json").read_text(encoding="utf-8"))
    live_sample = [p for p in v4["pools"] if not p["dead"]]
    known_dead = [p for p in v4["pools"] if p["dead"]]
    known_addrs = {p["address"] for p in v4["pools"]}
    print(f"v4 base: {len(live_sample)} live, {len(known_dead)} dead")

    candidates: dict[str, dict] = {}
    for dex, pages in (("pumpswap", range(80, 401)), ("raydium", range(80, 201))):
        for page in pages:
            try:
                rows = fu._get(f"/onchain/networks/solana/dexes/{dex}/pools?page={page}")["data"]
            except Exception as exc:  # noqa: BLE001
                print(f"{dex} page {page}: {exc}", file=sys.stderr)
                break
            if not rows:
                print(f"{dex}: list exhausted at page {page}")
                break
            for p in rows:
                a = p["attributes"]
                created = a.get("pool_created_at") or ""
                if CREATED_MIN <= created < CREATED_MAX and a["address"] not in candidates \
                        and a["address"] not in known_addrs:
                    candidates[a["address"]] = a
            time.sleep(0.15)
        print(f"after {dex}: {len(candidates)} new candidates")

    new_dead = []
    checked = 0
    for addr, attrs in candidates.items():
        if checked >= MAX_OHLCV:
            break
        checked += 1
        try:
            candles = fu._ohlcv(addr)
        except Exception:  # noqa: BLE001
            continue
        if len(candles) < MIN_CANDLES_DEAD:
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
    universe = live_sample + all_dead
    print(f"v5 universe: {len(universe)} pools ({len(all_dead)} dead, {len(live_sample)} live)")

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
        "universe-2026-12-07-v5",
        {"fetched_at": v4["fetched_at"], "pools": universe, "summary": result.summary,
         "universe_note": v4.get("universe_note", "") +
                          f" Dead set extended by deep-tail scan (round 3): {len(all_dead)} total."},
    )
    print(f"snapshot: {path}")
    print(json.dumps(result.summary, indent=2))


if __name__ == "__main__":
    main()
