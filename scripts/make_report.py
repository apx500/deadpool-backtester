"""Render the HTML dashboard for a saved snapshot.

Loads a snapshot JSON from data/snapshots/, re-runs the backtest on it
(deterministic — the numbers always match the snapshot's stored
summary), and writes reports/<snapshot>-report.html.

Usage: .venv/bin/python scripts/make_report.py <snapshot-file>
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from deadpool.engine.backtest import PoolSeries, run_backtest
from deadpool.engine.costs import CostModel
from deadpool.engine.strategies import StrategyConfig
from deadpool.report import render_report


def main() -> None:
    snap_path = Path(sys.argv[1])
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    pools = [
        PoolSeries(address=p["address"], candles=p["candles"],
                   reserve_usd=p["reserve_in_usd"], dead=p["dead"])
        for p in snap["pools"]
    ]
    result = run_backtest(
        pools,
        StrategyConfig(name="momentum_breakout", lookback=10, stop_loss_pct=0.20,
                       max_holding_days=14),
        CostModel(),
    )
    if result.summary != snap.get("summary"):
        print("WARNING: re-run summary differs from the snapshot's stored summary",
              file=sys.stderr)
    meta = {p["address"]: p for p in snap["pools"]}
    page = render_report(
        result, meta,
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        universe_note=snap.get("universe_note", ""),
    )
    out_dir = ROOT / "reports"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / (snap_path.stem + "-report.html")
    out.write_text(page, encoding="utf-8")
    print(f"report: {out} ({len(page):,} bytes)")
    print(json.dumps(result.summary, indent=2))


if __name__ == "__main__":
    main()
