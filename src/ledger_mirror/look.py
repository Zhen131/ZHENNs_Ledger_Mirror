"""Layer 3, look before you leap: a thought now, similar moments then, what
happened next. The matching is by fields, the facts are arithmetic, and only
the final paragraph comes from a model. Fewer than three similar moments
give dates only, never an average.

The facts are computed first (``Facts.by_type`` and friends hold numbers) and
worded afterwards, per language, by ``fact_lines``. The sheet the model reads
is always the English wording; another language only changes what is shown."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .i18n import DEFAULT_LANGUAGE, field_label, translator, value_label
from .mirror import MIN_GROUP, spoken
from .schema import NoteFields

MATCH_FIELDS = ("valence", "arousal", "intent", "reason", "expectation")


@dataclass
class HorizonFacts:
    due: int
    right: int
    mean: float  # fractions, not percentages: 0.034 is +3.4%
    worst: float
    best: float


@dataclass
class TypeFacts:
    n: int
    too_recent: int
    horizons: dict[int, HorizonFacts] = field(default_factory=dict)  # only the horizons with at least one due trade


@dataclass
class Facts:
    now: NoteFields
    matched: pd.DataFrame
    matched_on: list[str]
    horizons: tuple[int, ...] = (7, 30, 90)
    lines: list[str] = field(default_factory=list)  # the English sheet, what the model reads
    stated: dict[str, str] = field(default_factory=dict)  # the fields the thought states, in MATCH_FIELDS order
    silent: int = 0  # trades in the table that carry no words at all
    min_group: int = MIN_GROUP
    by_type: dict[str, TypeFacts] = field(default_factory=dict)  # "buy" / "sell", only the types that occur among the matches

    def sheet(self) -> str:
        return "\n".join(self.lines)

    def dates(self) -> list[str]:
        return sorted(str(d)[:10] for d in self.matched["occurred_at"])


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
    """Count first: the matches, per type the due trades at each horizon and how they turned out.
    ``lines`` is the English wording of those counts (the sheet the model reads)."""
    matched, matched_on = find_similar(now, table)
    facts = Facts(now=now, matched=matched, matched_on=matched_on, horizons=horizons)
    facts.stated = {name: now.value_of(name) for name in MATCH_FIELDS if now.value_of(name) != "unstated"}
    facts.silent = int((table["source"] == "silent").sum()) if "source" in table else int((~table["has_words"]).sum())
    if not matched.empty and len(matched) >= MIN_GROUP:
        for trade_type in ("buy", "sell"):
            subset = matched[matched["type"] == trade_type]
            if subset.empty:
                continue
            type_facts = TypeFacts(n=int(len(subset)), too_recent=int(subset[f"score_{horizons[0]}d"].isna().sum()))
            for n in horizons:
                due = subset[f"score_{n}d"].dropna()
                if len(due) == 0:
                    continue
                type_facts.horizons[n] = HorizonFacts(
                    due=int(len(due)), right=int((due > 0).sum()), mean=float(due.mean()), worst=float(due.min()), best=float(due.max())
                )
            facts.by_type[trade_type] = type_facts
    facts.lines = fact_lines(facts, DEFAULT_LANGUAGE)
    return facts


def _pct(value: float) -> str:
    return f"{value * 100:+.1f}%"


def _pairs(facts: Facts, names, language: str) -> str:
    """``valence=positive, arousal=calm`` — field names and values as the language shows them."""
    t = translator(language)
    return t("punct.list").join(f"{field_label(language, name)}={value_label(language, name, facts.stated[name])}" for name in names)


def fact_lines(facts: Facts, language: str = DEFAULT_LANGUAGE) -> list[str]:
    """The fact sheet, one sentence per line, worded in ``language`` from the counts in ``facts``."""
    t = translator(language)
    lines = [t("facts.now", fields=_pairs(facts, facts.stated, language) or t("facts.now_nothing"))]
    if facts.matched.empty:
        lines.append(t("facts.none"))
        return lines
    matched_desc = _pairs(facts, facts.matched_on, language)
    if len(facts.matched) < facts.min_group:
        lines.append(t("facts.few", n=len(facts.matched), fields=matched_desc, dates=t("punct.list").join(facts.dates()), min_group=facts.min_group))
        lines.append(t("facts.silent", n=facts.silent))
        return lines
    lines.append(t("facts.many", n=len(facts.matched), fields=matched_desc))
    for trade_type in ("buy", "sell"):
        type_facts = facts.by_type.get(trade_type)
        if type_facts is None:
            continue
        lines.append(t(f"facts.of_those.{trade_type}", n=type_facts.n))
        if type_facts.too_recent:
            lines.append(t("facts.too_recent", n=type_facts.too_recent))
        for days, h in type_facts.horizons.items():
            lines.append(t("facts.horizon", days=days, due=h.due, right=h.right, mean=_pct(h.mean), worst=_pct(h.worst), best=_pct(h.best)))
    lines.append(t("facts.silent", n=facts.silent))
    return lines


def template_summary(facts: Facts, language: str = DEFAULT_LANGUAGE) -> str:
    """A model-free paragraph from the same facts, used when the model misbehaves."""
    t = translator(language)
    if facts.matched.empty:
        return t("template.none")
    if len(facts.matched) < facts.min_group:
        times = t("template.once") if len(facts.matched) == 1 else t("template.times", n=len(facts.matched))
        return t("template.few", times=times, dates=t("punct.list").join(facts.dates()))
    parts = [t("template.many", n=len(facts.matched))]
    for trade_type in ("buy", "sell"):
        for days, h in facts.by_type.get(trade_type, TypeFacts(0, 0)).horizons.items():
            parts.append(t("template.horizon", days=days, due=h.due, right=h.right, mean=_pct(h.mean), worst=_pct(h.worst), best=_pct(h.best)))
    return t("punct.clause").join(parts) + t("punct.end")
