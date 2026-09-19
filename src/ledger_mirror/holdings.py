"""Positions and average cost replayed from the trade table.

Every trade moves the position — non-decision trades included — because the
holdings are a fact, not a sample. Average cost excludes fees, as in
``disposition.py``. A sell never takes a position below zero (a sell of a
gifted coin has no cost basis and leaves the position at zero).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from .prices import CandleStore, Provider


@dataclass(frozen=True)
class Position:
    quantity: float
    average_cost: float


Positions = dict[str, Position]


def apply_trade(positions: Positions, asset: str, trade_type: str, quantity: float, price: float) -> Positions:
    """A new positions dict with one trade applied."""
    current = positions.get(asset, Position(0.0, 0.0))
    updated = dict(positions)
    if trade_type == "buy":
        new_quantity = current.quantity + quantity
        new_cost = ((current.quantity * current.average_cost) + (quantity * price)) / new_quantity
        updated[asset] = Position(new_quantity, new_cost)
    else:
        updated[asset] = Position(max(current.quantity - quantity, 0.0), current.average_cost)
    return updated


@dataclass
class Replay:
    """Positions before each trade of the time-ordered table, and after the last."""

    ordered: pd.DataFrame  # sorted by moment_utc, stable; index preserved
    before: list[Positions]  # before[i] = positions before ordered.iloc[i]
    final: Positions

    def before_index(self, label) -> Positions:
        position = self.ordered.index.get_loc(label)
        return self.before[position]

    def after_index(self, label) -> Positions:
        position = self.ordered.index.get_loc(label)
        return self.before[position + 1] if position + 1 < len(self.before) else self.final

    def at(self, moment: datetime) -> Positions:
        """Positions after every trade whose moment is <= ``moment``."""
        count = int((self.ordered["moment_utc"] <= moment).sum())
        return self.before[count] if count < len(self.before) else self.final


def replay_positions(trades: pd.DataFrame) -> Replay:
    ordered = trades.sort_values("moment_utc", kind="stable")
    before: list[Positions] = []
    positions: Positions = {}
    for row in ordered.itertuples():
        before.append(positions)
        positions = apply_trade(positions, row.asset_symbol, row.type, float(row.quantity), float(row.price))
    return Replay(ordered=ordered, before=before, final=positions)


def held_assets(positions: Positions) -> list[str]:
    return [asset for asset, position in positions.items() if position.quantity > 0]


def market_value(
    positions: Positions,
    store: CandleStore,
    markets: dict[str, tuple[Provider, str]],
    moment: datetime,
    at_or_before: bool = False,
) -> tuple[float, int]:
    """Sum of quantity × hourly close at ``moment`` over held assets.

    Returns (value, number of held assets skipped for lack of a price).
    """
    value, missing = 0.0, 0
    for asset in held_assets(positions):
        provider, symbol = markets[asset]
        close = store.close_before(provider, symbol, moment) if at_or_before else store.close_at(provider, symbol, moment)
        if close is None:
            missing += 1
            continue
        value += positions[asset].quantity * close
    return value, missing
