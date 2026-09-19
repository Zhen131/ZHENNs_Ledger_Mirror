"""The disposition effect, counted the way Odean (1998) counts it.

On every day the trader sells something, look at every position held at the
start of that day. A position sold that day is *realized*; every other one is
*paper*. Each is a gain or a loss relative to its average purchase price.

    PGR = realized gains / (realized gains + paper gains)
    PLR = realized losses / (realized losses + paper losses)
    disposition effect = PGR − PLR        (between −1 and 1; > 0 means the
                                           trader sells winners and keeps losers)

Average cost excludes fees, matching the rest of this program. Positions
opened and closed on the same day are counted as realized against the cost of
that day's purchases. Trades marked ``non_decision`` (see ``decisions.py``)
still move the positions but never make a sale day or count as realized.

Reference: Odean, T. (1998). Are Investors Reluctant to Realize Their Losses?
Journal of Finance, 53(5), 1775–1798.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

from .prices import CandleStore, Provider


@dataclass
class DispositionResult:
    realized_gains: int = 0
    paper_gains: int = 0
    realized_losses: int = 0
    paper_losses: int = 0
    sale_days: int = 0
    positions_without_price: int = 0
    per_day: list[dict] = field(default_factory=list)

    @property
    def pgr(self) -> float | None:
        total = self.realized_gains + self.paper_gains
        return self.realized_gains / total if total else None

    @property
    def plr(self) -> float | None:
        total = self.realized_losses + self.paper_losses
        return self.realized_losses / total if total else None

    @property
    def disposition_effect(self) -> float | None:
        if self.pgr is None or self.plr is None:
            return None
        return self.pgr - self.plr

    def report(self) -> str:
        lines = [
            f"Sale days: {self.sale_days}",
            f"Realized gains {self.realized_gains}, paper gains {self.paper_gains}",
            f"Realized losses {self.realized_losses}, paper losses {self.paper_losses}",
            f"Positions skipped for lack of a price: {self.positions_without_price}",
        ]
        if self.pgr is not None:
            lines.append(f"PGR (share of gains realized): {self.pgr:.2f}")
        if self.plr is not None:
            lines.append(f"PLR (share of losses realized): {self.plr:.2f}")
        if self.disposition_effect is not None:
            lines.append(f"Disposition effect (PGR − PLR): {self.disposition_effect:+.2f}")
        else:
            lines.append("Disposition effect: not computable (a side has no observations)")
        return "\n".join(lines)


def compute_disposition(
    trades: pd.DataFrame,
    store: CandleStore,
    markets: dict[str, tuple[Provider, str]],
) -> DispositionResult:
    result = DispositionResult()
    if trades.empty:
        return result

    frame = trades.sort_values("moment_utc", kind="stable").copy()
    frame["day"] = frame["moment_utc"].map(lambda m: m.date())
    if "non_decision" not in frame:
        frame["non_decision"] = False
    positions: dict[str, tuple[float, float]] = {}  # asset -> (quantity, average cost)

    for day, day_trades in frame.groupby("day", sort=True):
        # Only decision sells make a sale day and count as realized; every trade moves positions.
        sells = day_trades[(day_trades["type"] == "sell") & ~day_trades["non_decision"].astype(bool)]
        if not sells.empty:
            result.sale_days += 1
            eval_moment: datetime = sells["moment_utc"].iloc[0]
            sold_assets = set(sells["asset_symbol"])
            day_record = {"day": str(day), "realized": [], "paper": []}

            for asset, (quantity, average_cost) in list(positions.items()):
                if quantity <= 0:
                    continue
                if asset in sold_assets:
                    _count_realized(result, day_record, asset, sells, average_cost)
                else:
                    price = store.close_at(*markets[asset], eval_moment)
                    if price is None:
                        result.positions_without_price += 1
                        continue
                    if price > average_cost:
                        result.paper_gains += 1
                        day_record["paper"].append((asset, "gain"))
                    else:
                        result.paper_losses += 1
                        day_record["paper"].append((asset, "loss"))

            for asset in sold_assets - {a for a, (q, _) in positions.items() if q > 0}:
                buys_today = day_trades[(day_trades["asset_symbol"] == asset) & (day_trades["type"] == "buy")]
                if buys_today.empty:
                    continue  # a sell with no known cost basis is not counted
                cost = float((buys_today["price"] * buys_today["quantity"]).sum() / buys_today["quantity"].sum())
                _count_realized(result, day_record, asset, sells, cost)
            result.per_day.append(day_record)

        for row in day_trades.itertuples():
            quantity, average_cost = positions.get(row.asset_symbol, (0.0, 0.0))
            if row.type == "buy":
                new_quantity = quantity + row.quantity
                new_cost = ((quantity * average_cost) + (row.quantity * row.price)) / new_quantity
                positions[row.asset_symbol] = (new_quantity, new_cost)
            else:
                positions[row.asset_symbol] = (max(quantity - row.quantity, 0.0), average_cost)

    return result


def _count_realized(result: DispositionResult, day_record: dict, asset: str, sells: pd.DataFrame, average_cost: float) -> None:
    asset_sells = sells[sells["asset_symbol"] == asset]
    sell_price = float((asset_sells["price"] * asset_sells["quantity"]).sum() / asset_sells["quantity"].sum())
    if sell_price > average_cost:
        result.realized_gains += 1
        day_record["realized"].append((asset, "gain"))
    else:
        result.realized_losses += 1
        day_record["realized"].append((asset, "loss"))
