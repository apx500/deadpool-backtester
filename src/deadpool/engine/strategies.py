"""Strategy rules. A strategy maps a candle series to entry/exit signals.

Strategies (PLAN.md): momentum breakout, mean reversion,
liquidity-filtered entry. Signals are pure functions of past candles —
no look-ahead: a signal at candle i may only use candles <= i.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StrategyConfig:
    name: str = "momentum_breakout"
    lookback: int = 10          # candles used by the entry rule
    stop_loss_pct: float = 0.20
    max_holding_days: int = 14
    min_reserve_usd: float = 0.0  # liquidity filter; 0 = off
    reversion_deviation: float = 0.05  # mean-reversion entry: close this far below the lookback mean


def momentum_breakout_signals(closes: list[float], cfg: StrategyConfig) -> list[bool]:
    """Entry signal: close breaks above the max close of the prior
    `lookback` candles."""
    signals: list[bool] = []
    for i in range(len(closes)):
        if i < cfg.lookback:
            signals.append(False)
        else:
            signals.append(closes[i] > max(closes[i - cfg.lookback : i]))
    return signals


def mean_reversion_signals(closes: list[float], cfg: StrategyConfig) -> list[bool]:
    """Entry signal: close is at least `reversion_deviation` below the
    mean close of the prior `lookback` candles (oversold dip)."""
    signals: list[bool] = []
    for i in range(len(closes)):
        if i < cfg.lookback:
            signals.append(False)
        else:
            mean = sum(closes[i - cfg.lookback : i]) / cfg.lookback
            signals.append(closes[i] < mean * (1.0 - cfg.reversion_deviation))
    return signals


def signals_for(closes: list[float], cfg: StrategyConfig) -> list[bool]:
    """Dispatch by strategy name. `liquidity_filtered` is momentum
    breakout plus the pool-level reserve filter applied by the engine."""
    if cfg.name == "mean_reversion":
        return mean_reversion_signals(closes, cfg)
    # momentum_breakout and liquidity_filtered share the entry rule.
    return momentum_breakout_signals(closes, cfg)


def passes_liquidity_filter(reserve_usd: float, cfg: StrategyConfig) -> bool:
    """Pool-level filter: skip pools whose current reserve is below the
    configured minimum. Off when min_reserve_usd is 0."""
    return reserve_usd >= cfg.min_reserve_usd
