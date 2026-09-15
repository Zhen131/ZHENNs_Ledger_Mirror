"""Layer 3, look before you leap: a thought now, similar moments then, what
happened next. The matching is by fields, the facts are arithmetic, and only
the final paragraph comes from a model."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .schema import NoteFields

MATCH_FIELDS = ("emotion", "market_view", "intent", "reason", "expectation")


@dataclass
class Facts:
    now: NoteFields
    matched: pd.DataFrame
    matched_on: list[str]
    horizons: tuple[int, ...] = (7, 30, 90)
    lines: list[str] = field(default_factory=list)

    def sheet(self) -> str:
        return "\n".join(self.lines)


def find_similar(now: NoteFields, table: pd.DataFrame, min_matches: int = 1) -> tuple[pd.DataFrame, list[str]]:
    """Past trades whose stated fields agree with the thought's stated fields.

    Only fields the thought actually states take part. A trade matches when
    every one of those fields agrees; if nothing matches, the requirement is
    relaxed one field at a time (rarest field dropped first) down to
    ``min_matches``.
    """
    stated = [name for name in MATCH_FIELDS if getattr(now, name).value != "unstated"]
    if not stated:
        return table.iloc[0:0], []
    spoken = table[table["has_raw_text"]]
    for keep in range(len(stated), min_matches - 1, -1):
        for subset in _combinations(stated, keep):
            mask = pd.Series(True, index=spoken.index)
            for name in subset:
                mask &= spoken[name] == getattr(now, name).value
            hits = spoken[mask]
            if len(hits):
                return hits, list(subset)
    return table.iloc[0:0], []


def _combinations(items: list[str], size: int):
    from itertools import combinations

    # prefer keeping earlier (more telling) fields: emotion, then market_view, ...
    return combinations(items, size)


def build_facts(now: NoteFields, table: pd.DataFrame, horizons=(7, 30, 90)) -> Facts:
    matched, matched_on = find_similar(now, table)
    facts = Facts(now=now, matched=matched, matched_on=matched_on, horizons=horizons)
    stated = {name: getattr(now, name).value for name in MATCH_FIELDS if getattr(now, name).value != "unstated"}
    facts.lines.append("What you wrote just now, in fields: " + (", ".join(f"{k}={v}" for k, v in stated.items()) or "nothing the fields can hold"))
    if matched.empty:
        facts.lines.append("Similar past moments: none found in your records.")
        return facts
    facts.lines.append(f"Similar past moments: {len(matched)}, matched on " + ", ".join(f"{n}={stated[n]}" for n in matched_on) + ".")
    for trade_type in ("buy", "sell"):
        subset = matched[matched["type"] == trade_type]
        if subset.empty:
            continue
        facts.lines.append(f"Of those, {len(subset)} were {trade_type}s.")
        too_recent = int(subset[f"score_{horizons[0]}d"].isna().sum())
        if too_recent:
            facts.lines.append(f"  {too_recent} of them are too recent to score at any horizon yet.")
        for n in horizons:
            col = f"score_{n}d"
            due = subset[col].dropna()
            if len(due) == 0:
                continue
            facts.lines.append(
                f"  {n} days later: {len(due)} due, {int((due > 0).sum())} turned out right, "
                f"mean score {due.mean() * 100:+.1f}%, worst {due.min() * 100:+.1f}%, best {due.max() * 100:+.1f}%."
            )
    silent_same = table[(~table["has_raw_text"])]
    facts.lines.append(f"For comparison, {len(silent_same)} of your trades carry no note at all.")
    return facts


def template_summary(facts: Facts) -> str:
    """A model-free paragraph from the same facts, used when the model misbehaves."""
    if facts.matched.empty:
        return "There is no earlier moment in your records that reads like this one, so there is nothing to compare it with yet."
    parts = [f"You have been here {len(facts.matched)} times before, judging by what you wrote."]
    for line in facts.lines:
        if line.strip().startswith(("7 days", "30 days", "90 days")):
            parts.append(line.strip().rstrip("."))
    return " ".join(parts) + "."
