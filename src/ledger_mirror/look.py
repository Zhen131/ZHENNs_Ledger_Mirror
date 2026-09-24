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

from .i18n import DEFAULT_LANGUAGE, field_label, text, translator, value_label
from .mirror import MIN_GROUP, spoken
from .schema import NoteFields
from .verdict import KINDS, Light, horizon_said, light_days, lights_for, main_kind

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


# ---------------------------------------------------------------- the light (52B): new lines after the old ones


@dataclass
class Look:
    """Page 3's whole answer. ``facts`` is exactly what ``build_facts`` gives (its lines never change);
    the light's lines come after them, then the diary's block when a diary was given.
    ``sheet()`` is what the model reads: the old lines, then the new."""

    facts: Facts
    days: int  # how many days on the light looks
    said: str | None  # the horizon the thought states, None when it states none
    extra: dict[str, HorizonFacts] = field(default_factory=dict)  # per type, the light's horizon when it is not 7, 30 or 90
    lights: dict[str, Light] = field(default_factory=dict)  # one per type: the similar ones against your usual
    main: str = "buy"  # the type whose light is the main one
    journal: object | None = None  # ``journal.JournalFacts`` when a diary was given; None leaves everything as it was

    @property
    def light(self) -> Light:
        return self.lights[self.main]

    def shown(self) -> list[str]:
        """The types whose usual and verdict the sheet states: those among the matches, and the main one."""
        present = set(self.facts.matched["type"]) if not self.facts.matched.empty else set()
        return [kind for kind in KINDS if kind in present or kind == self.main]

    def trade_lines(self, language: str = DEFAULT_LANGUAGE) -> list[str]:
        """The facts card: the old lines, then the light's."""
        return fact_lines(self.facts, language) + verdict_lines(self, language)

    def journal_lines(self, language: str = DEFAULT_LANGUAGE) -> list[str]:
        """The diary's block; empty when no diary was given."""
        if self.journal is None:
            return []
        from .journal import journal_lines

        return journal_lines(self.journal, language)

    def lines(self, language: str = DEFAULT_LANGUAGE) -> list[str]:
        return self.trade_lines(language) + self.journal_lines(language)

    def sheet(self) -> str:
        return "\n".join(self.lines(DEFAULT_LANGUAGE))

    def model_sheet(self) -> str:
        """What the model reads and what its paragraph is checked against (55B S-1): ``model_lines`` in English."""
        return "\n".join(model_lines(self, DEFAULT_LANGUAGE))


def _horizon_facts(scores: pd.Series) -> HorizonFacts | None:
    due = scores.dropna()
    if len(due) == 0:
        return None
    return HorizonFacts(due=int(len(due)), right=int((due > 0).sum()), mean=float(due.mean()), worst=float(due.min()), best=float(due.max()))


def build_look(now: NoteFields, table: pd.DataFrame, journal: pd.DataFrame | None = None) -> Look:
    """``build_facts`` as it always was, then the light: how far ahead it looks and, when that is
    1 or 120 days, the similar trades' numbers at that horizon; one light per type; the main one.
    ``journal`` is the diary's own table (``journal.journal_table``), looked at apart from the trades."""
    facts = build_facts(now, table)
    look = Look(facts=facts, days=light_days(now), said=horizon_said(now))
    look.lights = lights_for(facts.matched, table, look.days)
    similar = facts.matched["type"].value_counts().to_dict() if not facts.matched.empty else {}
    look.main = main_kind(now, similar)
    if journal is not None:
        from .journal import build_journal

        look.journal = build_journal(now, journal, look.days)
    column = f"score_{look.days}d"
    if look.days not in facts.horizons and column in facts.matched:
        for trade_type in facts.by_type:
            numbers = _horizon_facts(facts.matched.loc[facts.matched["type"] == trade_type, column])
            if numbers is not None:
                look.extra[trade_type] = numbers
    return look


def verdict_lines(look: Look, language: str = DEFAULT_LANGUAGE) -> list[str]:
    """The light's lines, worded in ``language``: how far it looks and why; the extra horizon's numbers;
    per type your usual and the verdict."""
    t = translator(language)
    if look.said is None:
        lines = [t("verdict.days.unsaid", days=look.days)]
    else:
        lines = [t("verdict.days.said", horizon=value_label(language, "horizon", look.said), days=look.days)]
    for trade_type in ("buy", "sell"):
        h = look.extra.get(trade_type)
        if h is not None:
            lines.append(t("verdict.extra", kind=t(f"verdict.kind.{trade_type}"), days=look.days, due=h.due, right=h.right,
                           mean=_pct(h.mean), worst=_pct(h.worst), best=_pct(h.best)))
    for kind in look.shown():
        lines += light_lines(look.lights[kind], t(f"verdict.kind.{kind}"), "verdict", language)
    return lines


def _share(right: int, due: int) -> str:
    return f"{right / due * 100:.1f}%"


def light_lines(light: Light, kind: str, area: str, language: str = DEFAULT_LANGUAGE) -> list[str]:
    """Two lines for one light: your usual at its horizon, then the verdict in its fixed words.
    ``kind`` is already worded; ``area`` picks the trades' keys (``verdict``) or the diary's (``journal``)."""
    t = translator(language)
    usual = light.usual
    if usual.due == 0:
        first = t(f"{area}.usual_none", kind=kind, days=light.days)
    else:
        first = t(f"{area}.usual", kind=kind, days=light.days, due=usual.due, right=usual.right, share=_share(usual.right, usual.due), mean=_pct(usual.mean))
    return [first, t(f"{area}.line", kind=kind, level=t(f"verdict.level.{light.level}"))]


def verdict_sentence(look: Look, language: str = DEFAULT_LANGUAGE) -> str:
    """One sentence with the main light, in its fixed words: what the template ends with."""
    t = translator(language)
    return t("verdict.sentence", days=look.days, kind=t(f"verdict.kind.{look.main}"), level=t(f"verdict.level.{look.light.level}"))


def look_template(look: Look, language: str = DEFAULT_LANGUAGE) -> str:
    """The model-free paragraph: ``template_summary`` exactly as before, then the main light's sentence."""
    return template_summary(look.facts, language) + text(language, "punct.sentence") + verdict_sentence(look, language)


# ---------------------------------------------------------------- what the model reads (55B S-1): only the light's horizon


def _model_block(facts: Facts, days: int, area: str, language: str = DEFAULT_LANGUAGE) -> list[str]:
    """The similar ones as the model reads them: what they were found by, how many of each type, and per type
    only the light's horizon — due, right (and their share), mean. No other horizon, no worst or best, no too-recent line.
    ``area`` picks the trades' keys (``facts``) or the diary's (``journal``)."""
    t = translator(language)
    if facts.matched.empty:
        return [t(f"{area}.none")]
    fields = _pairs(facts, facts.matched_on, language)
    if len(facts.matched) < facts.min_group:
        return [t(f"{area}.few", n=len(facts.matched), fields=fields, dates=t("punct.list").join(facts.dates()), min_group=facts.min_group)]
    prefix = "sheet.journal_horizon" if area == "journal" else "sheet.horizon"
    column = f"score_{days}d"
    lines = [t(f"{area}.many", n=len(facts.matched), fields=fields)]
    for kind in KINDS:
        type_facts = facts.by_type.get(kind)
        if type_facts is None:
            continue
        lines.append(t(f"{area}.of_those.{kind}", n=type_facts.n))
        h = _horizon_facts(facts.matched.loc[facts.matched["type"] == kind, column]) if column in facts.matched else None
        if h is None:
            lines.append(t(f"{prefix}_none", days=days))
        else:
            lines.append(t(prefix, days=days, due=h.due, right=h.right, share=_share(h.right, h.due), mean=_pct(h.mean)))
    return lines


def model_lines(look: Look, language: str = DEFAULT_LANGUAGE) -> list[str]:
    """The sheet the model reads, worded in ``language``: the thought in fields; the similar trades at the light's
    horizon only; per type shown your usual and the verdict; then the diary's block the same way when there is one."""
    t = translator(language)
    facts = look.facts
    lines = [t("facts.now", fields=_pairs(facts, facts.stated, language) or t("facts.now_nothing"))]
    lines += _model_block(facts, look.days, "facts", language)
    for kind in look.shown():
        lines += light_lines(look.lights[kind], t(f"verdict.kind.{kind}"), "verdict", language)
    if look.journal is not None:
        diary = look.journal
        lines += _model_block(diary.facts, look.days, "journal", language)
        for kind in diary.shown():
            lines += light_lines(diary.lights[kind], t(f"journal.kind.{kind}"), "journal", language)
    return lines

