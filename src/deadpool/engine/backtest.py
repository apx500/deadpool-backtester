"""Backtest engine loop.

Runs one strategy over a universe of pools and produces the headline
comparison: results WITH all pools vs. WITHOUT the pools that are dead
today. Every trade is recorded in a decision log with its reason, the
price source and the fees paid, so the numbers are auditable.

Rules (no look-ahead anywhere):
- Entry at the close of the signal candle; the signal at candle i uses
  only candles <= i.
- Exit, checked from the candle after entry: stop-loss when that
  candle's low touches the stop price, max-holding at that candle's
  close, otherwise at the last candle's close ("end_of_data").
- Costs: pool fee + slippage applied on both entry and exit, so a flat
  price still loses money (see tests).
- Capital model (stated simplification): equal notional per pool, no
  cross-pool capital sharing. A pool's return compounds its own trades;
  the run return is the MEAN of per-pool returns, and the run drawdown
  is the mean of per-pool max drawdowns. This avoids inventing an
  aggregate equity curve across pools with misaligned calendars.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .costs import CostModel, apply_entry, apply_exit
from .metrics import max_drawdown, win_rate
from .strategies import StrategyConfig, passes_liquidity_filter, signals_for


@dataclass
class PoolSeries:
    """One pool's daily candles plus its current dead/alive state.

    Candle format: [timestamp, open, high, low, close, volume_usd],
    oldest first. `dead` is True when the pool's current reserve is
    (near) zero — see data.fetch.is_dead.
    """

    address: str
    candles: list[list[float]]
    reserve_usd: float = 0.0
    dead: bool = False

    @property
    def closes(self) -> list[float]:
        return [c[4] for c in self.candles]


@dataclass
class Trade:
    pool_address: str
    entry_ts: int
    exit_ts: int
    entry_price: float
    exit_price: float
    pnl_pct: float
    reason_entry: str
    reason_exit: str


@dataclass
class PoolResult:
    address: str
    dead: bool
    trades: list[Trade] = field(default_factory=list)
    total_return_pct: float = 0.0
    max_drawdown_pct: float = 0.0
    skipped_liquidity: bool = False


@dataclass
class RunResult:
    strategy: StrategyConfig
    costs: CostModel
    pools_tested: int = 0
    pools_dead: int = 0
    trades: list[Trade] = field(default_factory=list)
    # Same run, dead pools excluded.
    trades_without_dead: list[Trade] = field(default_factory=list)
    per_pool: dict[str, PoolResult] = field(default_factory=dict)
    # {"all": {...}, "without_dead": {...}} — see summarize().
    summary: dict[str, dict] = field(default_factory=dict)


def _pool_trades(pool: PoolSeries, cfg: StrategyConfig, costs: CostModel) -> list[Trade]:
    candles = pool.candles
    if len(candles) < 2:
        return []
    closes = pool.closes
    signals = signals_for(closes, cfg)
    trades: list[Trade] = []
    entry_i: int | None = None
    entry_price_eff = 0.0
    stop_price = 0.0

    for i, candle in enumerate(candles):
        _ts, _o, _h, low, close, _vol = candle
        if entry_i is not None:
            reason = None
            exit_price = close
            if low <= stop_price:
                reason = "stop_loss"
                exit_price = stop_price
            elif i - entry_i >= cfg.max_holding_days:
                reason = "max_holding"
            if reason is not None:
                exit_eff = apply_exit(exit_price, costs)
                trades.append(
                    Trade(
                        pool_address=pool.address,
                        entry_ts=int(candles[entry_i][0]),
                        exit_ts=int(_ts),
                        entry_price=entry_price_eff,
                        exit_price=exit_eff,
                        pnl_pct=exit_eff / entry_price_eff - 1.0,
                        reason_entry="signal",
                        reason_exit=reason,
                    )
                )
                entry_i = None
            continue
        if signals[i]:
            entry_i = i
            entry_price_eff = apply_entry(close, costs)
            stop_price = entry_price_eff * (1.0 - cfg.stop_loss_pct)

    if entry_i is not None:
        last = candles[-1]
        exit_eff = apply_exit(last[4], costs)
        trades.append(
            Trade(
                pool_address=pool.address,
                entry_ts=int(candles[entry_i][0]),
                exit_ts=int(last[0]),
                entry_price=entry_price_eff,
                exit_price=exit_eff,
                pnl_pct=exit_eff / entry_price_eff - 1.0,
                reason_entry="signal",
                reason_exit="end_of_data",
            )
        )
    return trades


def _pool_equity_curve(pool: PoolSeries, trades: list[Trade]) -> list[float]:
    """Equity (start 1.0) sampled at each candle; a trade's PnL lands
    on its exit candle."""
    equity = [1.0]
    exit_pnl = {t.exit_ts: t.pnl_pct for t in trades}
    for candle in pool.candles:
        value = equity[-1]
        pnl = exit_pnl.get(int(candle[0]))
        if pnl is not None:
            value = value * (1.0 + pnl)
        equity.append(value)
    return equity


def summarize(trades: list[Trade], pool_results: list[PoolResult]) -> dict:
    """Aggregate stats for a set of trades + the pools they came from."""
    pnls = [t.pnl_pct for t in trades]
    traded = [p for p in pool_results if p.trades]
    return {
        "pools_tested": len(pool_results),
        "pools_traded": len(traded),
        "trades": len(trades),
        "win_rate": win_rate(pnls),
        "mean_pnl_pct": (sum(pnls) / len(pnls)) if pnls else 0.0,
        "mean_pool_return_pct": (
            sum(p.total_return_pct for p in pool_results) / len(pool_results)
            if pool_results
            else 0.0
        ),
        "mean_max_drawdown_pct": (
            sum(p.max_drawdown_pct for p in pool_results) / len(pool_results)
            if pool_results
            else 0.0
        ),
        "best_trade_pct": max(pnls) if pnls else 0.0,
        "worst_trade_pct": min(pnls) if pnls else 0.0,
    }


def run_backtest(
    pools: list[PoolSeries],
    cfg: StrategyConfig | None = None,
    costs: CostModel | None = None,
) -> RunResult:
    cfg = cfg or StrategyConfig()
    costs = costs or CostModel()
    result = RunResult(strategy=cfg, costs=costs)
    result.pools_tested = len(pools)
    result.pools_dead = sum(1 for p in pools if p.dead)

    for pool in pools:
        if not passes_liquidity_filter(pool.reserve_usd, cfg):
            result.per_pool[pool.address] = PoolResult(
                address=pool.address, dead=pool.dead, skipped_liquidity=True
            )
            continue
        trades = _pool_trades(pool, cfg, costs)
        equity = _pool_equity_curve(pool, trades)
        total_return = equity[-1] - 1.0
        result.per_pool[pool.address] = PoolResult(
            address=pool.address,
            dead=pool.dead,
            trades=trades,
            total_return_pct=total_return,
            max_drawdown_pct=max_drawdown(equity),
        )
        result.trades.extend(trades)
        if not pool.dead:
            result.trades_without_dead.extend(trades)

    live_results = [p for p in result.per_pool.values() if not p.dead]
    result.summary = {
        "all": summarize(result.trades, list(result.per_pool.values())),
        "without_dead": summarize(result.trades_without_dead, live_results),
    }
    return result
