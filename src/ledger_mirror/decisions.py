"""Trades that were not decisions.

Some trades in a ledger are not the trader judging anything: a coin bought for
an exchange task and sold minutes later, or a coin that arrived as an airdrop,
interest or a platform gift and was simply sold. Feeding those into a
behavioural indicator adds noise, so they are marked here and every indicator,
mirror table and similarity search leaves them out of its *samples*.

They are never dropped from the trade table. Holdings, average cost and cash
are always computed from every trade; a non-decision trade only stops being a
sample (it is not counted in n, nor in any numerator or denominator).

Reasons, in the order they are applied:

- ``task_roundtrip``: a buy followed within 15 minutes by a sell of the same
  asset whose quantity is at most 1.1 × the buy quantity. Both trades are
  marked. Only applies when both trades carry a clock time (``minute`` or
  ``second`` precision); day-precision pairs are counted separately, because
  two day-only trades on the same date sit at the same local noon and would
  always look like a round trip.
- ``gifted_asset``: a sell of an asset that had no buy before it, while the
  transfer log holds a ``gain`` transfer (airdrop, interest, platform gift)
  for that asset.
- ``no_cost_basis``: a sell with no buy before it and no gain transfer either.
  Without a cost basis the sell cannot be scored, and an average cost of zero
  would count it as a gain.
- ``recall_excluded``: the trade id is in the list the trader excluded while
  writing the recall sheet.

A trade can carry several reasons; they are joined with ``+``.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

TASK_WINDOW = timedelta(minutes=15)
TASK_QUANTITY_SLACK = 1.1
REASONS = ("task_roundtrip", "gifted_asset", "no_cost_basis", "recall_excluded")
CLOCK_PRECISIONS = ("minute", "second")


def load_excluded_ids(path: str | Path | None) -> set[str]:
    if path is None:
        return set()
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"{path} must hold a JSON array of trade ids")
    return {str(item) for item in raw}


def gain_assets(transfers: Iterable[dict[str, Any]]) -> set[str]:
    """Assets that ever arrived as a gain (airdrop, interest, platform gift)."""
    return {str(t.get("assetSymbol")) for t in transfers if t.get("category") == "gain"}


def mark_non_decisions(
    trades: pd.DataFrame,
    transfers: Iterable[dict[str, Any]] = (),
    excluded_ids: Iterable[str] = (),
) -> pd.DataFrame:
    """Return a copy of ``trades`` with ``non_decision`` and ``non_decision_reason``.

    Rows, order and index are unchanged; nothing is dropped.
    """
    frame = trades.copy()
    reasons: dict[Any, list[str]] = {index: [] for index in frame.index}
    if frame.empty:
        frame["non_decision"] = pd.Series(dtype=bool)
        frame["non_decision_reason"] = pd.Series(dtype=object)
        return frame

    ordered = frame.sort_values("moment_utc", kind="stable")
    ordered = ordered.assign(seq=range(len(ordered)))
    precision = ordered["time_precision"] if "time_precision" in ordered else pd.Series("second", index=ordered.index)

    # task_roundtrip
    for _, group in ordered.groupby("asset_symbol", sort=False):
        buys = group[group["type"] == "buy"]
        sells = group[group["type"] == "sell"]
        paired: set[Any] = set()
        for buy in buys.itertuples():
            for sell in sells.itertuples():
                if sell.Index in paired or sell.seq <= buy.seq:
                    continue
                delta = sell.moment_utc - buy.moment_utc
                if delta < timedelta(0) or delta > TASK_WINDOW:
                    continue
                if sell.quantity > buy.quantity * TASK_QUANTITY_SLACK:
                    continue
                paired.add(sell.Index)
                if precision[buy.Index] in CLOCK_PRECISIONS and precision[sell.Index] in CLOCK_PRECISIONS:
                    reasons[buy.Index].append("task_roundtrip")
                    reasons[sell.Index].append("task_roundtrip")
                break

    # gifted_asset / no_cost_basis
    gifted = gain_assets(transfers)
    seen_buy: set[str] = set()
    for row in ordered.itertuples():
        if row.type == "buy":
            seen_buy.add(row.asset_symbol)
            continue
        if row.asset_symbol in seen_buy:
            continue
        reasons[row.Index].append("gifted_asset" if row.asset_symbol in gifted else "no_cost_basis")

    # recall_excluded
    excluded = {str(i) for i in excluded_ids}
    if excluded:
        for row in frame.itertuples():
            if str(row.trade_id) in excluded:
                reasons[row.Index].append("recall_excluded")

    frame["non_decision"] = [bool(reasons[index]) for index in frame.index]
    frame["non_decision_reason"] = pd.Series(
        [("+".join(reasons[index]) if reasons[index] else None) for index in frame.index],
        index=frame.index,
        dtype=object,
    )
    return frame


def count_day_precision_pairs(trades: pd.DataFrame) -> int:
    """Buy→sell pairs that would be round trips but involve a day-only trade.

    Reported, never marked: a day-only trade has no clock time, so the
    interval to a same-day sell is an artefact of placing it at local noon.
    """
    if trades.empty or "time_precision" not in trades:
        return 0
    ordered = trades.sort_values("moment_utc", kind="stable").assign(seq=range(len(trades)))
    count = 0
    for _, group in ordered.groupby("asset_symbol", sort=False):
        buys = group[group["type"] == "buy"]
        sells = group[group["type"] == "sell"]
        paired: set[Any] = set()
        for buy in buys.itertuples():
            for sell in sells.itertuples():
                if sell.Index in paired or sell.seq <= buy.seq:
                    continue
                delta = sell.moment_utc - buy.moment_utc
                if delta < timedelta(0) or delta > TASK_WINDOW:
                    continue
                if sell.quantity > buy.quantity * TASK_QUANTITY_SLACK:
                    continue
                paired.add(sell.Index)
                if buy.time_precision not in CLOCK_PRECISIONS or sell.time_precision not in CLOCK_PRECISIONS:
                    count += 1
                break
    return count


def non_decision_summary(frame: pd.DataFrame) -> pd.DataFrame:
    """Counts per reason (a trade with two reasons is counted under both)."""
    rows = []
    reason_col = frame["non_decision_reason"] if "non_decision_reason" in frame else pd.Series(dtype=object)
    for reason in REASONS:
        hits = int(reason_col.map(lambda r: isinstance(r, str) and reason in r.split("+")).sum()) if len(reason_col) else 0
        rows.append({"reason": reason, "trades": hits})
    total = int(frame["non_decision"].sum()) if "non_decision" in frame else 0
    rows.append({"reason": "any (distinct trades)", "trades": total})
    rows.append({"reason": "day-precision pairs not marked", "trades": count_day_precision_pairs(frame)})
    return pd.DataFrame(rows)


def decisions_only(frame: pd.DataFrame) -> pd.DataFrame:
    """The rows that may be used as samples. Missing column → every row."""
    if "non_decision" not in frame:
        return frame
    return frame[~frame["non_decision"].astype(bool)]
