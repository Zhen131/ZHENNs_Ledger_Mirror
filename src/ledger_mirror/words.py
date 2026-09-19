"""Which trades carry words the trader actually wrote.

Both ``note`` and ``rawText`` are optional on a trade, and most of what they
hold is not a human sentence at all: the history-conversion tool wrote a fixed
template into ``rawText`` and some programs store a JSON blob there. Only text
that is none of those counts as the trader's own words. ``note`` is looked at
first; when both columns are human text, ``note`` wins.
"""

from __future__ import annotations

import json
from typing import Any

import pandas as pd

MACHINE_MARKERS = (
    "完全成交现货",
    "按该委托的账单余额变动合并",
    "按委托合并",
    "Structured ledger entry",
    "替代原手工录入",
)


def is_machine_text(text: Any) -> bool:
    """True for empty text, template sentences and JSON blobs."""
    if not isinstance(text, str):
        return True
    stripped = text.strip()
    if not stripped:
        return True
    if any(marker in stripped for marker in MACHINE_MARKERS):
        return True
    if stripped.startswith("{"):
        try:
            json.loads(stripped)
        except ValueError:
            return False
        return True
    return False


def human_text(trade: Any) -> str | None:
    """The trader's own words on this trade, or None.

    ``trade`` may be a ``Trade`` (``note`` / ``raw_text``) or any object with
    those attributes. ``note`` is preferred over ``rawText``.
    """
    for candidate in (getattr(trade, "note", None), getattr(trade, "raw_text", None)):
        if not is_machine_text(candidate):
            return candidate
    return None


def human_text_of(note: Any, raw_text: Any) -> str | None:
    """Same rule on two plain values."""
    for candidate in (note, raw_text):
        if not is_machine_text(candidate):
            return candidate
    return None


def add_words_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Add ``words`` and ``has_words`` from ``note`` / ``raw_text`` columns."""
    frame = frame.copy()
    notes = frame["note"] if "note" in frame else pd.Series([None] * len(frame), index=frame.index)
    raws = frame["raw_text"] if "raw_text" in frame else pd.Series([None] * len(frame), index=frame.index)
    words = [human_text_of(n, r) for n, r in zip(notes, raws)]
    frame["words"] = pd.Series(words, index=frame.index, dtype=object)
    frame["has_words"] = [w is not None for w in words]
    return frame
