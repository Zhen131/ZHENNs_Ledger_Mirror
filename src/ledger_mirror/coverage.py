"""How many trades carry words the trader wrote.

These numbers decide how much of the mirror can be built at all, so they are
the first thing to compute on a fresh export. The main measure is
``has_words`` (see ``words.py``): a note or rawText that is neither empty, nor
a template sentence, nor a JSON blob. ``has_raw_text`` and ``has_note`` are
kept as secondary counts.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .words import add_words_columns


@dataclass(frozen=True)
class Coverage:
    trades: int
    with_words: int
    with_raw_text: int
    with_note: int
    with_either: int
    by_month: pd.DataFrame  # columns: month, trades, with_words, with_raw_text, with_note
    by_type: pd.DataFrame  # columns: type, trades, with_words
    words_lengths: pd.Series  # character counts of the trader's own words
    non_decisions: pd.DataFrame | None = None  # columns: reason, trades (from decisions.py)

    @property
    def words_share(self) -> float:
        return self.with_words / self.trades if self.trades else 0.0

    @property
    def raw_text_share(self) -> float:
        return self.with_raw_text / self.trades if self.trades else 0.0


def compute_coverage(trades: pd.DataFrame) -> Coverage:
    if trades.empty:
        empty = pd.DataFrame()
        return Coverage(0, 0, 0, 0, 0, empty, empty, pd.Series(dtype=int))

    frame = trades.copy()
    if "has_words" not in frame:
        frame = add_words_columns(frame)
    frame["month"] = frame["occurred_at"].str.slice(0, 7)
    by_month = (
        frame.groupby("month")
        .agg(
            trades=("trade_id", "size"),
            with_words=("has_words", "sum"),
            with_raw_text=("has_raw_text", "sum"),
            with_note=("has_note", "sum"),
        )
        .reset_index()
    )
    by_type = (
        frame.groupby("type")
        .agg(trades=("trade_id", "size"), with_words=("has_words", "sum"))
        .reset_index()
    )
    lengths = frame.loc[frame["has_words"], "words"].map(lambda w: len(str(w).strip()))
    non_decisions = None
    if "non_decision" in frame:
        from .decisions import non_decision_summary

        non_decisions = non_decision_summary(frame)
    return Coverage(
        trades=int(len(frame)),
        with_words=int(frame["has_words"].sum()),
        with_raw_text=int(frame["has_raw_text"].sum()),
        with_note=int(frame["has_note"].sum()),
        with_either=int((frame["has_raw_text"] | frame["has_note"]).sum()),
        by_month=by_month,
        by_type=by_type,
        words_lengths=lengths.astype(int),
        non_decisions=non_decisions,
    )


def coverage_report(coverage: Coverage) -> str:
    """A plain-text report with counts only. Never prints note contents."""
    if coverage.trades == 0:
        return "No trades in this export."
    lines = [
        f"Trades: {coverage.trades}",
        f"With words (the trader's own text): {coverage.with_words} ({coverage.words_share:.0%})",
        f"With rawText of any kind: {coverage.with_raw_text} ({coverage.raw_text_share:.0%})",
        f"With note of any kind: {coverage.with_note}",
        f"With either column non-empty: {coverage.with_either}",
    ]
    if len(coverage.words_lengths):
        lines.append(
            "words length (chars): "
            f"median {int(coverage.words_lengths.median())}, "
            f"min {int(coverage.words_lengths.min())}, "
            f"max {int(coverage.words_lengths.max())}"
        )
    lines.append("")
    lines.append("By month:")
    lines.append(coverage.by_month.to_string(index=False))
    lines.append("")
    lines.append("By type:")
    lines.append(coverage.by_type.to_string(index=False))
    if coverage.non_decisions is not None:
        lines.append("")
        lines.append("Non-decision trades (kept for holdings, never used as samples):")
        lines.append(coverage.non_decisions.to_string(index=False))
    return "\n".join(lines)
