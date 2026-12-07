"""Risk metrics for a finished run: max drawdown, volatility, win rate,
exposure time, worst trades. Pure functions — unit-tested in tests/.
"""

from __future__ import annotations

import math


def max_drawdown(equity: list[float]) -> float:
    """Largest peak-to-trough decline, as a fraction (0.25 = -25%)."""
    peak = -math.inf
    worst = 0.0
    for value in equity:
        peak = max(peak, value)
        if peak > 0:
            worst = max(worst, (peak - value) / peak)
    return worst


def win_rate(pnls: list[float]) -> float:
    if not pnls:
        return 0.0
    return sum(1 for p in pnls if p > 0) / len(pnls)


def volatility(daily_returns: list[float]) -> float:
    """Population stdev of daily returns (not annualised)."""
    if len(daily_returns) < 2:
        return 0.0
    mean = sum(daily_returns) / len(daily_returns)
    var = sum((r - mean) ** 2 for r in daily_returns) / len(daily_returns)
    return math.sqrt(var)
