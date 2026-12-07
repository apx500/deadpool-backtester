"""Unit tests for the backtest engine: signals, exits, costs and the
with/without-dead-pools comparison. All synthetic candles, so the
numbers below are exact, not market-dependent."""

from deadpool.engine.backtest import PoolSeries, run_backtest
from deadpool.engine.costs import CostModel
from deadpool.engine.strategies import (
    StrategyConfig,
    mean_reversion_signals,
    momentum_breakout_signals,
)

NO_COSTS = CostModel(pool_fee_pct=0.0, slippage_pct=0.0)
TS0 = 1_700_000_000


def candles_from_closes(closes, start_ts=TS0):
    """Daily candles with open=high=low=close=price, volume 1000."""
    out = []
    for i, c in enumerate(closes):
        ts = start_ts + i * 86_400
        out.append([float(ts), float(c), float(c), float(c), float(c), 1000.0])
    return out


def pool(closes, address="pool1", reserve=1000.0, dead=False):
    return PoolSeries(
        address=address,
        candles=candles_from_closes(closes),
        reserve_usd=reserve,
        dead=dead,
    )


def test_momentum_signal_needs_breakout_above_prior_max():
    cfg = StrategyConfig(lookback=3)
    closes = [1.0, 1.0, 1.0, 1.0, 1.5]
    signals = momentum_breakout_signals(closes, cfg)
    assert signals == [False, False, False, False, True]


def test_flat_series_never_trades():
    result = run_backtest([pool([10.0] * 30)], StrategyConfig(lookback=5), NO_COSTS)
    assert result.trades == []
    assert result.summary["all"]["trades"] == 0


def test_mean_reversion_signal_on_dip():
    cfg = StrategyConfig(name="mean_reversion", lookback=3, reversion_deviation=0.05)
    closes = [10.0, 10.0, 10.0, 9.0]
    assert mean_reversion_signals(closes, cfg) == [False, False, False, True]


def test_stop_loss_exits_at_stop_price():
    closes = [10.0] * 5 + [11.0, 5.0, 5.0]
    cfg = StrategyConfig(lookback=3, stop_loss_pct=0.20, max_holding_days=14)
    result = run_backtest([pool(closes)], cfg, NO_COSTS)
    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade.reason_exit == "stop_loss"
    # Entered at 11, stop at 11 * 0.8 = 8.8, exited there.
    assert trade.entry_price == 11.0
    assert trade.exit_price == 8.8
    assert abs(trade.pnl_pct - (8.8 / 11.0 - 1.0)) < 1e-9


def test_max_holding_exits_on_schedule():
    closes = [10.0] * 5 + [11.0, 11.5, 12.0]
    cfg = StrategyConfig(lookback=3, stop_loss_pct=0.50, max_holding_days=2)
    result = run_backtest([pool(closes)], cfg, NO_COSTS)
    assert len(result.trades) == 1
    assert result.trades[0].reason_exit == "max_holding"
    # Entered at candle 5 (11.0), exited at candle 7 close (12.0).
    assert result.trades[0].exit_price == 12.0


def test_open_position_exits_at_end_of_data():
    closes = [10.0] * 5 + [11.0, 12.0]
    cfg = StrategyConfig(lookback=3, stop_loss_pct=0.50, max_holding_days=99)
    result = run_backtest([pool(closes)], cfg, NO_COSTS)
    assert len(result.trades) == 1
    assert result.trades[0].reason_exit == "end_of_data"
    assert result.trades[0].exit_price == 12.0


def test_costs_make_a_flat_trade_lose_money():
    closes = [10.0] * 5 + [11.0, 11.0, 11.0, 11.0, 11.0]
    cfg = StrategyConfig(lookback=3, stop_loss_pct=0.50, max_holding_days=2)
    result = run_backtest([pool(closes)], cfg, CostModel())
    assert len(result.trades) == 1
    assert result.trades[0].pnl_pct < 0  # fee + slippage both sides


def test_dead_pool_exclusion_changes_the_comparison():
    # Live pool wins, dead pool loses — dropping the dead pool must
    # improve the headline numbers (the survivorship bias itself).
    live = pool([10.0] * 5 + [11.0, 13.0, 13.0], address="live", dead=False)
    dead = pool([10.0] * 5 + [11.0, 5.0, 5.0], address="dead", dead=True)
    cfg = StrategyConfig(lookback=3, stop_loss_pct=0.20, max_holding_days=14)
    result = run_backtest([live, dead], cfg, NO_COSTS)
    assert result.pools_tested == 2
    assert result.pools_dead == 1
    assert len(result.trades) == 2
    assert len(result.trades_without_dead) == 1
    assert result.trades_without_dead[0].pool_address == "live"
    assert (
        result.summary["without_dead"]["mean_pool_return_pct"]
        > result.summary["all"]["mean_pool_return_pct"]
    )


def test_liquidity_filter_skips_low_reserve_pool():
    thin = pool([10.0] * 5 + [11.0, 12.0], address="thin", reserve=5.0)
    cfg = StrategyConfig(lookback=3, min_reserve_usd=100.0, max_holding_days=99)
    result = run_backtest([thin], cfg, NO_COSTS)
    assert result.trades == []
    assert result.per_pool["thin"].skipped_liquidity is True
