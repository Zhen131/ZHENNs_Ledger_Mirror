"""How many trades carry a note in the trader's own words.

These numbers decide how much of the mirror can be built at all, so they are
the first thing to compute on a fresh export.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Coverage:
    trades: int
    with_raw_text: int
    with_note: int
    with_either: int
    by_month: pd.DataFrame  # columns: month, trades, with_raw_text, with_note
    by_type: pd.DataFrame  # columns: type, trades, with_raw_text
    raw_text_lengths: pd.Series  # character counts of non-empty rawText

    @property
    def raw_text_share(self) -> float:
        return self.with_raw_text / self.trades if self.trades else 0.0


def compute_coverage(trades: pd.DataFrame) -> Coverage:
    if trades.empty:
        empty = pd.DataFrame()
        return Coverage(0, 0, 0, 0, empty, empty, pd.Series(dtype=int))

    frame = trades.copy()
    frame["month"] = frame["occurred_at"].str.slice(0, 7)
    by_month = (
        frame.groupby("month")
        .agg(
            trades=("trade_id", "size"),
            with_raw_text=("has_raw_text", "sum"),
            with_note=("has_note", "sum"),
        )
        .reset_index()
    )
    by_type = (
        frame.groupby("type")
        .agg(trades=("trade_id", "size"), with_raw_text=("has_raw_text", "sum"))
        .reset_index()
    )
    lengths = frame.loc[frame["has_raw_text"], "raw_text"].str.strip().str.len()
    return Coverage(
        trades=int(len(frame)),
        with_raw_text=int(frame["has_raw_text"].sum()),
        with_note=int(frame["has_note"].sum()),
        with_either=int((frame["has_raw_text"] | frame["has_note"]).sum()),
        by_month=by_month,
        by_type=by_type,
        raw_text_lengths=lengths.astype(int),
    )


def coverage_report(coverage: Coverage) -> str:
    """A plain-text report with counts only. Never prints note contents."""
    if coverage.trades == 0:
        return "No trades in this export."
    lines = [
        f"Trades: {coverage.trades}",
        f"With rawText: {coverage.with_raw_text} ({coverage.raw_text_share:.0%})",
        f"With note: {coverage.with_note}",
        f"With either: {coverage.with_either}",
    ]
    if len(coverage.raw_text_lengths):
        lines.append(
            "rawText length (chars): "
            f"median {int(coverage.raw_text_lengths.median())}, "
            f"min {int(coverage.raw_text_lengths.min())}, "
            f"max {int(coverage.raw_text_lengths.max())}"
        )
    lines.append("")
    lines.append("By month:")
    lines.append(coverage.by_month.to_string(index=False))
    lines.append("")
    lines.append("By type:")
    lines.append(coverage.by_type.to_string(index=False))
    return "\n".join(lines)
