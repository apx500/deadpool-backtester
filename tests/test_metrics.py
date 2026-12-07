"""Smoke tests for the pure math that already exists in the scaffold.
The full PnL-math test suite lands with the engine (8-10 Dec)."""

import math

from deadpool.engine.costs import CostModel, apply_entry, apply_exit
from deadpool.engine.metrics import max_drawdown, win_rate


def test_max_drawdown():
    assert max_drawdown([100, 120, 90, 110]) == 0.25
    assert max_drawdown([100, 101, 102]) == 0.0


def test_win_rate():
    assert win_rate([1.0, -0.5, 2.0, -1.0]) == 0.5
    assert win_rate([]) == 0.0


def test_costs_round_trip_loses_money_at_flat_price():
    costs = CostModel()
    assert apply_entry(100.0, costs) > 100.0
    assert apply_exit(100.0, costs) < 100.0
    assert math.isclose(costs.round_trip_pct, 1 - (1 - 0.0075) ** 2)
