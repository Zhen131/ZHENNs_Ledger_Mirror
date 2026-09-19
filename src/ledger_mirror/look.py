"""Layer 3, look before you leap: a thought now, similar moments then, what
happened next. The matching is by fields, the facts are arithmetic, and only
the final paragraph comes from a model. Fewer than three similar moments
give dates only, never an average."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .mirror import MIN_GROUP, spoken
from .schema import NoteFields

MATCH_FIELDS = ("valence", "arousal", "intent", "reason", "expectation")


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
    """Past trades with words whose stated fields agree with the thought's stated fields.

    Only fields the thought actually states take part. A trade matches when
    every one of those fields agrees; if nothing matches, the requirement is
    relaxed one field at a time (later fields dropped first) down to
    ``min_matches``. Non-decision trades are not in the table at all.
    """
    stated = [name for name in MATCH_FIELDS if now.value_of(name) != "unstated"]
    if not stated:
        return table.iloc[0:0], []
    candidates = spoken(table)
    for keep in range(len(stated), min_matches - 1, -1):
        for subset in _combinations(stated, keep):
            mask = pd.Series(True, index=candidates.index)
            for name in subset:
                mask &= candidates[name] == now.value_of(name)
            hits = candidates[mask]
            if len(hits):
                return hits, list(subset)
    return table.iloc[0:0], []


def _combinations(items: list[str], size: int):
    from itertools import combinations

    # prefer keeping earlier (more telling) fields: valence, then arousal, ...
    return combinations(items, size)


def build_facts(now: NoteFields, table: pd.DataFrame, horizons=(7, 30, 90)) -> Facts:
    matched, matched_on = find_similar(now, table)
    facts = Facts(now=now, matched=matched, matched_on=matched_on, horizons=horizons)
    stated = {name: now.value_of(name) for name in MATCH_FIELDS if now.value_of(name) != "unstated"}
    facts.lines.append("What you wrote just now, in fields: " + (", ".join(f"{k}={v}" for k, v in stated.items()) or "nothing the fields can hold"))
    if matched.empty:
        facts.lines.append("Similar past moments: none found in your records.")
        return facts
    matched_desc = ", ".join(f"{n}={stated[n]}" for n in matched_on)
    if len(matched) < MIN_GROUP:
        dates = ", ".join(sorted(str(d)[:10] for d in matched["occurred_at"]))
        facts.lines.append(f"Similar past moments: {len(matched)} (matched on {matched_desc}), on {dates}. Fewer than {MIN_GROUP}: too few to average, so no scores are given.")
        facts.lines.append(f"For comparison, {int((table['source'] == 'silent').sum()) if 'source' in table else 0} of your trades carry no words at all.")
        return facts
    facts.lines.append(f"Similar past moments: {len(matched)}, matched on {matched_desc}.")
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
    silent = int((table["source"] == "silent").sum()) if "source" in table else int((~table["has_words"]).sum())
    facts.lines.append(f"For comparison, {silent} of your trades carry no words at all.")
    return facts


def template_summary(facts: Facts) -> str:
    """A model-free paragraph from the same facts, used when the model misbehaves."""
    if facts.matched.empty:
        return "There is no earlier moment in your records that reads like this one, so there is nothing to compare it with yet."
    if len(facts.matched) < MIN_GROUP:
        dates = ", ".join(sorted(str(d)[:10] for d in facts.matched["occurred_at"]))
        times = "once" if len(facts.matched) == 1 else f"{len(facts.matched)} times"
        return f"You have been here {times} before, judging by what you wrote: on {dates}. That is too few moments to average, so no score is given."
    parts = [f"You have been here {len(facts.matched)} times before, judging by what you wrote."]
    for line in facts.lines:
        if line.strip().startswith(("7 days", "30 days", "90 days")):
            parts.append(line.strip().rstrip("."))
    return " ".join(parts) + "."
