"""First real backtest run (keyless GeckoTerminal public API — no API key).

Fetches a small live universe (trending Solana pools + the known
SOL/USDT pool + the proven-dead BTCTO pool), saves it as a snapshot
under data/snapshots/ for reproducibility, and runs the momentum
breakout strategy through the engine. Prints the with/without-dead
comparison as JSON.

Usage: .venv/bin/python scripts/first_backtest.py
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from deadpool.data.cache import save_snapshot
from deadpool.engine.backtest import PoolSeries, run_backtest
from deadpool.engine.costs import CostModel
from deadpool.engine.strategies import StrategyConfig

BASE = "https://api.geckoterminal.com/api/v2"
KNOWN_POOLS = [
    # SOL/USDT — long history, live.
    "7XawhbbxtsRcQA8KTkHT9f9nc6d69UwqCDh6U5EEbEmX",
    # BTCTO/SOL — proven dead (reserve $0.0) in DATA-PROOF.md.
    "EKspd4m9e3YTR8LiABNyvFPmRnd4pPGfj4rbnFqTkCFJ",
]
MIN_CANDLES = 15


def _get(path: str) -> dict:
    req = urllib.request.Request(
        BASE + path, headers={"accept": "application/json", "User-Agent": "deadpool-backtester/0.1"}
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _pool_detail(address: str) -> dict:
    data = _get(f"/networks/solana/pools/{address}")
    return data["data"]["attributes"]


def _pool_ohlcv(address: str, limit: int = 180) -> list[list[float]]:
    data = _get(
        f"/networks/solana/pools/{address}/ohlcv/day?aggregate=1&limit={limit}"
    )
    return data["data"]["attributes"]["ohlcv_list"]


def main() -> None:
    trending = _get("/networks/solana/trending_pools?page=1")["data"]
    time.sleep(2)
    trending.sort(
        key=lambda p: float(p["attributes"].get("volume_usd", {}).get("h24", 0) or 0),
        reverse=True,
    )
    addresses: list[str] = []
    for p in trending[:8]:
        addr = p["attributes"]["address"]
        if addr not in addresses:
            addresses.append(addr)
    for addr in KNOWN_POOLS:
        if addr not in addresses:
            addresses.append(addr)

    pools: list[PoolSeries] = []
    snapshot_pools = []
    for addr in addresses:
        try:
            detail = _pool_detail(addr)
            time.sleep(2)
            candles = _pool_ohlcv(addr)
            time.sleep(2)
        except Exception as exc:  # noqa: BLE001 - one bad pool must not kill the run
            print(f"skip {addr}: {exc}", file=sys.stderr)
            continue
        if len(candles) < MIN_CANDLES:
            print(f"skip {addr}: only {len(candles)} candles", file=sys.stderr)
            continue
        reserve = float(detail.get("reserve_in_usd") or 0)
        name = detail.get("name", addr)
        dead = reserve <= 1.0
        candles = sorted(candles, key=lambda c: c[0])
        pools.append(
            PoolSeries(address=addr, candles=candles, reserve_usd=reserve, dead=dead)
        )
        snapshot_pools.append(
            {"address": addr, "name": name, "reserve_in_usd": reserve,
             "dead": dead, "candles": candles}
        )
        print(f"{name} ({addr[:8]}…): {len(candles)} candles, reserve ${reserve:,.2f}, dead={dead}")

    result = run_backtest(
        pools,
        StrategyConfig(name="momentum_breakout", lookback=10, stop_loss_pct=0.20,
                       max_holding_days=14),
        CostModel(),  # 0.25% pool fee + 0.5% slippage, each side
    )
    path = save_snapshot(
        "first-run-2026-12-06",
        {"fetched_at": "2026-12-06T21:00+07:00", "pools": snapshot_pools,
         "summary": result.summary},
    )
    print(f"\nsnapshot: {path}")
    print(json.dumps(result.summary, indent=2))
    for trade in result.trades:
        print(
            f"trade {trade.pool_address[:8]}… "
            f"pnl={trade.pnl_pct:+.2%} exit={trade.reason_exit}"
        )


if __name__ == "__main__":
    main()
