"""Every sentence the demo pages show, in every language the pages offer.

One table per language, the same keys in each; ``text(language, key)`` reads
one entry. The English table holds the sentences byte for byte as the pages
rendered them before this module existed (``tests/golden/`` proves it), so
English never changes when a language is added. Adding a language is one
more table plus one entry in ``LANGUAGES``; the guards in
``tests/test_i18n.py`` list what is still missing.

Keys are named by area and element (``sidebar.title``,
``indicator.A3.subline``, ``value.valence.positive``), never by file.
Placeholders are ``{name}`` and must be the same in every language.

Not in here, on purpose: the trader's own words, asset symbols, numbers,
dates, references (``Odean 1998``), the command line's output, the prompts
the agents read, and the machine values of the fields (``positive``,
``cash_need``) — the table only decides how a machine value is displayed.

No Streamlit here: the tables are plain data and the tests read them offline.
"""

from __future__ import annotations

from collections.abc import Callable

DEFAULT_LANGUAGE = "en"

# Registered languages have a table; listed languages are the ones the switch
# offers and the guards require to be complete. A half-translated language
# may be registered without being listed.
LANGUAGES: tuple[str, ...] = ("en",)

# What the switch shows for each language: each name in its own language, never translated.
NATIVE_NAMES: dict[str, str] = {"en": "English", "zh-CN": "中文"}

# Keys whose value is deliberately the same in every language, with the reason. Kept short on purpose.
SAME_IN_EVERY_LANGUAGE: dict[str, str] = {
    "sidebar.title": "the product's name",
    "app.title": "the product's name again, as the browser tab shows it (a plain apostrophe, no HTML entity)",
    "chart.quadrants.count": "the statistician's n = 3 reads the same in every language (05A D-6)",
}

# (language, key) pairs that fell back to English at runtime. A test asserts it stays empty.
MISSING: set[tuple[str, str]] = set()


EN: dict[str, str] = {
    # ---- sidebar
    "sidebar.eyebrow": "Local-only mirror",
    "sidebar.title": "Zhenn&#8217;s Ledger Mirror",
    "sidebar.foot.reads": "Reads one exported backup on this machine and writes nothing.",
    "sidebar.foot.counts": "{decision_trades} decision trades · {with_words} with your own words.",
    # ---- navigation (also the page titles)
    "nav.checkup": "Check-up",
    "nav.mirror": "Mirror",
    "nav.look": "Look before you leap",
    # ---- page head
    "page.eyebrow": "Encrypted ledger, mirrored locally",
    "page.status": "Nothing leaves this machine",
    # ---- app
    "app.title": "Zhenn's Ledger Mirror",
    "app.loading": "Reading the ledger…",
    # ---- page 1: check-up
    "checkup.headline.decision_trades.label": "Decision trades",
    "checkup.headline.decision_trades.sub": "trades that were your own decisions",
    "checkup.headline.with_words.label": "Trades with words",
    "checkup.headline.with_words.sub": "carry a sentence you wrote",
    "checkup.headline.months.label": "Months covered",
    "checkup.headline.months.sub": "first trade to the latest one",
    "checkup.details.title": "Details",
    "checkup.details.sub": "Monthly turnover month by month (Barber & Odean definition, the orange line), A6 in the liquidation definition, and the four counts behind A1.",
    # ---- the six indicator cards
    "indicator.A1.name": "disposition effect",
    "indicator.A1.subline": "PGR − PLR · PGR {pgr}, PLR {plr}",
    "indicator.A1.n_label": "sale days",
    "indicator.A2.name": "monthly turnover",
    "indicator.A2.subline": "Barber & Odean 2000 definition · month-end definition {month_end}",
    "indicator.A2.n_label": "months",
    "indicator.A3.name": "chasing",
    "indicator.A3.subline": "baseline {baseline} · 30-day mean of those {top} vs the rest {rest}",
    "indicator.A3.subline_none": "share of buys in the asset's top 10% of 24-hour moves",
    "indicator.A3.n_label": "buys",
    "indicator.A4.name": "adding after a loss",
    "indicator.A4.subline": "next buy as a share of holdings · after a loss · after a gain",
    "indicator.A4.n_label": "sells followed by a buy",
    "indicator.A5.name": "rank effect",
    "indicator.A5.subline": "baseline {baseline} · sold the best or worst position",
    "indicator.A5.n_label": "sells",
    "indicator.A6.name": "repurchase after a sale",
    "indicator.A6.subline": "bought back within 90 days, any sale · after a gain · after a loss",
    "indicator.A6.n_label": "sells",
    "indicator.not_enough": "not enough",
    # ---- the status word under each card
    "status.ok": "enough trades",
    "status.small": "small sample",
    "status.none": "not computable",
    # ---- the Details card, right-hand table
    "details.a6.title": "A6 · repurchase after a liquidation",
    "details.after_gain": "after a gain",
    "details.after_loss": "after a loss",
    "details.a1.title": "A1 · the four counts behind PGR and PLR",
    "details.realised_gains": "realised gains",
    "details.paper_gains": "paper gains",
    "details.realised_losses": "realised losses",
    "details.paper_losses": "paper losses",
    # ---- page 2: mirror
    "mirror.headline.with_words.label": "With words",
    "mirror.headline.with_words.sub": "decision trades with a sentence of yours",
    "mirror.headline.silent.label": "Silent",
    "mirror.headline.silent.sub": "decision trades without one",
    "mirror.headline.mean.label": "Mean 30-day score, with words vs silent",
    "mirror.headline.mean.sub": "over {due_with_words} and {due_silent} trades whose 30 days have passed",
    "mirror.table.title": "What you said, what you did, what happened next",
    "mirror.table.sub": "Every decision trade that carries your own words, oldest first. A score is the price move 7, 30 and 90 days later, positive when the decision turned out right.",
    "mirror.toggle": "Show all eight fields",
    "mirror.quadrants.title": "How you felt vs what happened",
    "mirror.quadrants.sub": "Mean 30-day score by how you felt when you wrote; hollow = fewer than 3 trades. Not shown: {excluded} trades with words whose feeling was neutral or unstated.",
    # ---- the mirror table
    "table.date": "Date",
    "table.asset": "Asset",
    "table.side": "Side",
    "table.source": "Source",
    "table.what_you_wrote": "What you wrote",
    "table.score_days": "{n} d",
    "table.empty": "No trade carries your own words yet.",
    "side.buy": "Buy",
    "side.sell": "Sell",
    "source.at_the_time": "at the time",
    "source.recalled": "recalled",
    "source.journal": "journal",
    "score.not_yet": "not yet",
    # ---- the eight fields and every value they can take (display only; the data keeps the machine value)
    "field.valence": "valence",
    "field.arousal": "arousal",
    "field.expectation": "expectation",
    "field.intent": "intent",
    "field.reason": "reason",
    "field.horizon": "horizon",
    "field.certainty": "certainty",
    "field.self_control": "self-control",
    "value.valence.negative": "negative",
    "value.valence.neutral": "neutral",
    "value.valence.positive": "positive",
    "value.valence.unstated": "unstated",
    "value.arousal.calm": "calm",
    "value.arousal.activated": "activated",
    "value.arousal.unstated": "unstated",
    "value.expectation.up": "up",
    "value.expectation.down": "down",
    "value.expectation.unsure": "unsure",
    "value.expectation.unstated": "unstated",
    "value.intent.buy": "buy",
    "value.intent.add": "add",
    "value.intent.sell": "sell",
    "value.intent.reduce": "reduce",
    "value.intent.hold": "hold",
    "value.intent.wait": "wait",
    "value.intent.unstated": "unstated",
    "value.reason.plan": "plan",
    "value.reason.news": "news",
    "value.reason.technical": "technical",
    "value.reason.social": "social",
    "value.reason.gut": "gut",
    "value.reason.cash_need": "cash_need",
    "value.reason.unstated": "unstated",
    "value.horizon.intraday": "intraday",
    "value.horizon.days": "days",
    "value.horizon.weeks": "weeks",
    "value.horizon.months": "months",
    "value.horizon.years": "years",
    "value.horizon.unstated": "unstated",
    "value.certainty.strong": "strong",
    "value.certainty.weak": "weak",
    "value.certainty.unstated": "unstated",
    "value.self_control.restrained": "restrained",
    "value.self_control.gave_in": "gave_in",
    "value.self_control.unstated": "unstated",
    # ---- the two charts
    "chart.turnover.axis": "turnover per month",
    "chart.turnover.month": "month",
    "chart.turnover.barber_odean": "Barber & Odean",
    "chart.turnover.month_end": "month-end",
    "chart.quadrants.axis": "mean 30-day score (%)",
    "chart.quadrants.quadrant": "quadrant",
    "chart.quadrants.trades": "trades",
    "chart.quadrants.count": "n = {n}",
    # ---- page 3: look before you leap
    "look.input.title": "What are you thinking right now?",
    "look.input.sub": "Write it the way you would write it in the ledger. Nothing you type is saved.",
    "look.button": "Look",
    "look.hint": "about 30–60 seconds on this machine",
    "look.spinner": "Reading your words, then your records…",
    "look.fields.title": "In fields",
    "look.fields.sub": "What your sentence states, field by field; a field the sentence does not state stays unstated.",
    "look.fields.field": "Field",
    "look.fields.value": "Value",
    "look.fields.evidence": "Evidence, word for word",
    "look.facts.title": "Facts from your records",
    "look.facts.sub": "Counted from the trades that match the stated fields. Fewer than three matches give dates only.",
    "look.byline": "Written by {source} · {seconds} s",
    "look.source.model": "model",
    "look.source.template": "template",
    "look.disclaimer": "This is a summary of your own past records, not investment advice.",
    "look.error.empty": "Write down what you are thinking first; the box is empty.",
    "look.error.ollama_down": "Ollama is not running on this machine. Start it with ollama serve and try again.",
    # ---- the fact sheet (the English one is also what the model reads)
    "facts.now": "What you wrote just now, in fields: {fields}",
    "facts.now_nothing": "nothing the fields can hold",
    "facts.none": "Similar past moments: none found in your records.",
    "facts.few": "Similar past moments: {n} (matched on {fields}), on {dates}. Fewer than {min_group}: too few to average, so no scores are given.",
    "facts.many": "Similar past moments: {n}, matched on {fields}.",
    "facts.of_those.buy": "Of those, {n} were buys.",
    "facts.of_those.sell": "Of those, {n} were sells.",
    "facts.too_recent": "  {n} of them are too recent to score at any horizon yet.",
    "facts.horizon": "  {days} days later: {due} due, {right} turned out right, mean score {mean}, worst {worst}, best {best}.",
    "facts.silent": "For comparison, {n} of your trades carry no words at all.",
    # ---- the model-free paragraph
    "template.none": "There is no earlier moment in your records that reads like this one, so there is nothing to compare it with yet.",
    "template.few": "You have been here {times} before, judging by what you wrote: on {dates}. That is too few moments to average, so no score is given.",
    "template.once": "once",
    "template.times": "{n} times",
    "template.many": "You have been here {n} times before, judging by what you wrote.",
    "template.horizon": "{days} days later: {due} due, {right} turned out right, mean score {mean}, worst {worst}, best {best}",
    # ---- punctuation that differs between languages (no word in it, so the Chinese guard does not ask for a Chinese character)
    "punct.list": ", ",  # between the items of a list: field=value pairs, dates
    "punct.clause": " ",  # between the clauses of the template paragraph
    "punct.end": ".",  # the template paragraph's full stop
}

TABLES: dict[str, dict[str, str]] = {"en": EN}


def is_language(code: object) -> bool:
    """True for a language the switch offers (listed, not merely registered)."""
    return isinstance(code, str) and code in LANGUAGES


def text(language: str, key: str, **values: object) -> str:
    """The sentence ``key`` in ``language``. A key the English table does not
    have is a programming error and raises; a key the language's table does
    not have falls back to English and is recorded in ``MISSING``."""
    if key not in EN:
        raise KeyError(f"no such interface text: {key!r}")
    table = TABLES.get(language, EN)
    sentence = table.get(key)
    if sentence is None:
        MISSING.add((language, key))
        sentence = EN[key]
    return sentence.format(**values) if values else sentence


def translator(language: str) -> Callable[..., str]:
    """``t = translator(lang); t(key, **values)``."""

    def t(key: str, **values: object) -> str:
        return text(language, key, **values)

    return t


def field_label(language: str, field: str) -> str:
    """How a field is named on screen (``self_control`` → ``self-control``)."""
    return text(language, f"field.{field}")


def value_label(language: str, field: str, value: object) -> str:
    """How a field's value is shown: a dash for none or silent, otherwise the
    table's word for the machine value; a value the table does not know is shown as it is."""
    if value is None or value == "silent" or (isinstance(value, float) and value != value):
        return "—"
    key = f"value.{field}.{value}"
    return text(language, key) if key in EN else str(value)


__all__ = [
    "DEFAULT_LANGUAGE", "EN", "LANGUAGES", "MISSING", "NATIVE_NAMES", "SAME_IN_EVERY_LANGUAGE", "TABLES",
    "field_label", "is_language", "text", "translator", "value_label",
]
