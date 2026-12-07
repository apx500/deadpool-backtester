"""Trading costs. Costs are always visible next to every result —
pool fee + slippage assumption (sensitivity: 0.1% / 0.5% / 1%).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CostModel:
    pool_fee_pct: float = 0.0025   # typical Solana DEX pool fee tier
    slippage_pct: float = 0.005    # default assumption; toggle 0.001/0.005/0.01

    @property
    def round_trip_pct(self) -> float:
        one_side = self.pool_fee_pct + self.slippage_pct
        return 1.0 - (1.0 - one_side) ** 2


def apply_entry(price: float, costs: CostModel) -> float:
    """Effective buy price after fee + slippage."""
    return price * (1.0 + costs.pool_fee_pct + costs.slippage_pct)


def apply_exit(price: float, costs: CostModel) -> float:
    """Effective sell price after fee + slippage."""
    return price * (1.0 - costs.pool_fee_pct - costs.slippage_pct)
