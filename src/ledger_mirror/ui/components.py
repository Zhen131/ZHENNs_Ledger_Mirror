"""HTML fragments for the pages, built from plain data — no Streamlit here.

The pages hand these strings to ``st.html``. Every piece of text that comes
from the ledger (the trader's own words, asset symbols) is escaped; the
classes are defined in ``theme.CSS``. Every sentence comes from the i18n
table in the language the page was asked for; nothing here holds a sentence
of its own.
"""

from __future__ import annotations

import math
from html import escape

import pandas as pd

from ..i18n import DEFAULT_LANGUAGE, field_label, text, translator, value_label
from .data import STATUS_NONE, STATUS_OK, STATUS_SMALL, EXTRA_FIELD_COLUMNS, SCORE_HORIZONS, score_text

STATUS_DOT = {STATUS_NONE: "lm-dot-none", STATUS_SMALL: "lm-dot-small"}
STATUS_KEYS = {STATUS_OK: "status.ok", STATUS_SMALL: "status.small", STATUS_NONE: "status.none"}
TABLE_FIELD_COLUMNS = ("valence", "arousal", "intent", "reason")


def sidebar_head(language: str = DEFAULT_LANGUAGE) -> str:
    t = translator(language)
    # the title is the product's name with its own HTML entity, so it is not escaped
    return f'<div class="lm-side-eyebrow">{escape(t("sidebar.eyebrow"))}</div><div class="lm-side-title">{t("sidebar.title")}</div>'


def sidebar_foot(decision_trades: int, with_words: int, language: str = DEFAULT_LANGUAGE) -> str:
    t = translator(language)
    return (
        f'<div class="lm-side-foot">{escape(t("sidebar.foot.reads"))}<br>'
        f'{escape(t("sidebar.foot.counts", decision_trades=decision_trades, with_words=with_words))}</div>'
    )


def page_head(title: str, language: str = DEFAULT_LANGUAGE) -> str:
    """``title`` is the page's title in ``language`` (the navigation entry's, ``nav.*``)."""
    t = translator(language)
    return (
        '<div class="lm-page-head"><div>'
        f'<p class="lm-page-eyebrow">{escape(t("page.eyebrow"))}</p>'
        f'<h1 class="lm-page-title">{escape(title)}</h1></div>'
        f'<div class="lm-page-status">&#10003;&nbsp; {escape(t("page.status"))}</div></div>'
    )


def metric_grid(items: list[tuple[str, str, str | None]]) -> str:
    """A row of metric cards: (label, value, small line or None)."""
    cards = []
    for label, value, sub in items:
        small = " lm-small" if len(str(value)) > 12 else ""
        cards.append(
            '<div class="lm-card lm-metric">'
            f'<div class="lm-metric-label">{escape(label)}</div>'
            f'<div class="lm-metric-value{small}">{escape(str(value))}</div>'
            + (f'<div class="lm-metric-sub">{escape(sub)}</div>' if sub else "")
            + "</div>"
        )
    return f'<div class="lm-grid lm-grid-3">{"".join(cards)}</div>'


def checkup_headline_items(counts: dict, language: str = DEFAULT_LANGUAGE) -> list[tuple[str, str, str | None]]:
    """The three metric cards on top of page 1, from ``headline_counts``."""
    t = translator(language)
    return [
        (t("checkup.headline.decision_trades.label"), counts["decision_trades"], t("checkup.headline.decision_trades.sub")),
        (t("checkup.headline.with_words.label"), counts["with_words"], t("checkup.headline.with_words.sub")),
        (t("checkup.headline.months.label"), counts["months"], t("checkup.headline.months.sub")),
    ]


def mirror_headline_items(counts: dict, language: str = DEFAULT_LANGUAGE) -> list[tuple[str, str, str | None]]:
    """The three metric cards on top of page 2, from ``headline_counts``."""
    t = translator(language)
    return [
        (t("mirror.headline.with_words.label"), counts["with_words"], t("mirror.headline.with_words.sub")),
        (t("mirror.headline.silent.label"), counts["silent"], t("mirror.headline.silent.sub")),
        (
            t("mirror.headline.mean.label"),
            f"{percent(counts['mean_30d_with_words'])} · {percent(counts['mean_30d_silent'])}",
            t("mirror.headline.mean.sub", due_with_words=counts["due_30d_with_words"], due_silent=counts["due_30d_silent"]),
        ),
    ]


def card_head(title: str, sub: str | None = None) -> str:
    return f'<p class="lm-card-title">{escape(title)}</p>' + (f'<p class="lm-card-sub">{escape(sub)}</p>' if sub else "")


def card_head_for(area: str, language: str = DEFAULT_LANGUAGE, **values: object) -> str:
    """A card head whose title and subtitle are ``<area>.title`` and ``<area>.sub`` in the table."""
    return card_head(text(language, f"{area}.title"), text(language, f"{area}.sub", **values))


def card(title: str, sub: str | None, body: str) -> str:
    return f'<div class="lm-card">{card_head(title, sub)}<div style="margin-top:14px">{body}</div></div>'


def card_for(area: str, body: str, language: str = DEFAULT_LANGUAGE, **values: object) -> str:
    return card(text(language, f"{area}.title"), text(language, f"{area}.sub", **values), body)


def indicator_grid(cards: list[dict], language: str = DEFAULT_LANGUAGE) -> str:
    """The six check-up cards: eyebrow (name), reading, subline, n, source, status dot and word."""
    parts = []
    for item in cards:
        dot = STATUS_DOT.get(item["status"], "lm-dot-ok")
        small = " lm-small" if len(item["reading"]) > 12 else ""
        note = escape(item.get("note") or "")
        status_word = text(language, STATUS_KEYS.get(item["status"], "status.ok"))
        parts.append(
            '<div class="lm-card lm-metric">'
            f'<div class="lm-eyebrow">{escape(item["key"])} · {escape(item["name"])}</div>'
            f'<div class="lm-metric-value{small}">{escape(item["reading"])}</div>'
            f'<div class="lm-metric-sub">{escape(item["subline"])} · n = {item["n"]} {escape(item.get("n_label", ""))}</div>'
            f'<div class="lm-card-foot"><span>{escape(item["reference"])}</span>'
            f'<span title="{note}"><span class="lm-dot {dot}"></span>{escape(status_word)}</span></div>'
            "</div>"
        )
    return f'<div class="lm-grid lm-grid-3">{"".join(parts)}</div>'


def _fmt(value: float | None, digits: int = 3) -> str:
    return "—" if value is None else f"{value:+.{digits}f}"


def details_side(details: dict, language: str = DEFAULT_LANGUAGE) -> str:
    """The right-hand part of the Details card: A6 in the liquidation definition and A1's four counts."""
    t = translator(language)
    liq, counts = details["a6_liquidation"], details["a1_counts"]
    return (
        '<table class="lm-table">'
        f'<tr><th colspan="2">{escape(t("details.a6.title"))}</th></tr>'
        f'<tr><td class="lm-field">{escape(t("details.after_gain"))}</td><td class="lm-num">{_fmt(liq["after_gain"])} (n={liq["n_gain"]})</td></tr>'
        f'<tr><td class="lm-field">{escape(t("details.after_loss"))}</td><td class="lm-num">{_fmt(liq["after_loss"])} (n={liq["n_loss"]})</td></tr>'
        f'<tr><th colspan="2">{escape(t("details.a1.title"))}</th></tr>'
        f'<tr><td class="lm-field">{escape(t("details.realised_gains"))}</td><td class="lm-num">{counts["realized_gains"]}</td></tr>'
        f'<tr><td class="lm-field">{escape(t("details.paper_gains"))}</td><td class="lm-num">{counts["paper_gains"]}</td></tr>'
        f'<tr><td class="lm-field">{escape(t("details.realised_losses"))}</td><td class="lm-num">{counts["realized_losses"]}</td></tr>'
        f'<tr><td class="lm-field">{escape(t("details.paper_losses"))}</td><td class="lm-num">{counts["paper_losses"]}</td></tr>'
        "</table>"
    )


def _score_cell(value: float, shown: str) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        klass = "lm-muted"  # not due yet
    elif value < 0:
        klass = "lm-neg"
    else:
        klass = "lm-pos"
    return f'<td class="lm-num {klass}">{escape(shown)}</td>'


def mirror_table_html(rows: pd.DataFrame, all_fields: bool = False, language: str = DEFAULT_LANGUAGE) -> str:
    """One row per trade with words: date, asset, side, source, the words, the fields, three scores.
    The pill styles follow the machine values (``type``); the words shown are the row's labels."""
    t = translator(language)
    field_columns = list(TABLE_FIELD_COLUMNS) + (list(EXTRA_FIELD_COLUMNS) if all_fields else [])
    head = (
        f"<tr><th>{escape(t('table.date'))}</th><th>{escape(t('table.asset'))}</th><th>{escape(t('table.side'))}</th>"
        f"<th>{escape(t('table.source'))}</th><th>{escape(t('table.what_you_wrote'))}</th>"
        + "".join(f"<th>{escape(field_label(language, name))}</th>" for name in field_columns)
        + "".join(f'<th class="lm-num">{escape(t("table.score_days", n=n))}</th>' for n in SCORE_HORIZONS)
        + "</tr>"
    )
    body = []
    for row in rows.itertuples():
        side_class = "lm-pill-buy" if row.type == "buy" else "lm-pill-sell"
        cells = [
            f'<td class="lm-date">{escape(row.date)}</td>',
            f"<td><strong>{escape(str(row.asset))}</strong></td>",
            f'<td><span class="lm-pill {side_class}">{escape(row.side)}</span></td>',
            f'<td><span class="lm-pill lm-pill-src">{escape(str(row.source))}</span></td>',
            f'<td class="lm-words">{escape(str(row.what_you_wrote))}</td>',
        ]
        # a trade with words whose sentence was never extracted has no fields: show a dash, not "silent"
        cells += [f'<td class="lm-field">{escape(value_label(language, name, getattr(row, name)))}</td>' for name in field_columns]
        cells += [_score_cell(getattr(row, f"score_{n}d"), getattr(row, f"score_{n}d_text")) for n in SCORE_HORIZONS]
        body.append("<tr>" + "".join(cells) + "</tr>")
    if not body:
        body.append(f'<tr><td colspan="{8 + len(field_columns)}" class="lm-muted">{escape(t("table.empty"))}</td></tr>')
    return f'<div style="overflow-x:auto"><table class="lm-table">{head}{"".join(body)}</table></div>'


def field_rows_html(rows: list[dict], language: str = DEFAULT_LANGUAGE) -> str:
    t = translator(language)
    body = "".join(
        f'<tr><td class="lm-field">{escape(field_label(language, r["field"]))}</td>'
        f'<td>{escape(value_label(language, r["field"], r["value"]))}</td><td class="lm-muted">{escape(r["evidence"])}</td></tr>'
        for r in rows
    )
    return (
        f'<table class="lm-table"><tr><th>{escape(t("look.fields.field"))}</th><th>{escape(t("look.fields.value"))}</th>'
        f'<th>{escape(t("look.fields.evidence"))}</th></tr>{body}</table>'
    )


def facts_html(lines: list[str]) -> str:
    return f'<pre class="lm-mono">{escape(chr(10).join(lines))}</pre>'


# the light's colour follows its level; the words are always there too, so the colour is never the only signal
LIGHT_CLASS = {"worse": "lm-light-worse", "better": "lm-light-better"}


def light_badge(level: str, kind: str, days: int, area: str = "look", language: str = DEFAULT_LANGUAGE) -> str:
    """A dot, the level's fixed words, and what it was compared with at which horizon.
    ``area`` is ``look`` for the trades' light, ``journal`` for the diary's."""
    t = translator(language)
    kind_words = t(f"{'journal' if area == 'journal' else 'verdict'}.kind.{kind}")
    return (
        f'<div class="lm-light {LIGHT_CLASS.get(level, "lm-light-neutral")}"><span class="lm-light-dot"></span>'
        f'<span class="lm-light-level">{escape(t(f"verdict.level.{level}"))}</span>'
        f'<span class="lm-light-meta">{escape(t(f"{area}.light.meta", kind=kind_words, days=days))}</span></div>'
    )


def look_result_html(result, language: str = DEFAULT_LANGUAGE) -> list[str]:
    """Page 3's result, top to bottom: the main light; the fields; the facts; the diary's card when a diary
    was given (with its own light); the paragraph. ``result`` is a ``LookResult``."""
    pieces = []
    if result.light is not None:
        pieces.append(f'<div class="lm-card lm-light-card">{light_badge(result.light.level, result.light.kind, result.light.days, "look", language)}</div>')
    pieces.append(card_for("look.fields", field_rows_html(result.field_rows, language), language))
    pieces.append(card_for("look.facts", facts_html(result.fact_lines), language))
    if result.journal_lines is not None:
        badge = light_badge(result.journal_light.level, result.journal_light.kind, result.journal_light.days, "journal", language) if result.journal_light is not None else ""
        pieces.append(card_for("journal", badge + facts_html(result.journal_lines), language))
    pieces.append(accent_card(result.paragraph, result.disclaimer, look_byline(result.source, result.seconds, language)))
    return pieces


def accent_card(paragraph: str, disclaimer: str, byline: str) -> str:
    paragraphs = "".join(f"<p>{escape(part.strip())}</p>" for part in paragraph.split("\n\n") if part.strip())
    return (
        f'<div class="lm-accent-card">{paragraphs}'
        f'<p class="lm-disclaimer">{escape(disclaimer)}</p><p class="lm-byline">{escape(byline)}</p></div>'
    )


def look_byline(source: str, seconds: float, language: str = DEFAULT_LANGUAGE) -> str:
    """``Written by model · 42 s``; ``source`` is the machine value ``model`` or ``template``."""
    t = translator(language)
    return t("look.byline", source=t(f"look.source.{source}"), seconds=f"{seconds:.0f}")


def hint(language: str = DEFAULT_LANGUAGE) -> str:
    return f'<div class="lm-hint">{escape(text(language, "look.hint"))}</div>'


def percent(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:+.1f}%"


__all__ = [
    "accent_card", "card", "card_for", "card_head", "card_head_for", "checkup_headline_items", "details_side", "facts_html",
    "field_rows_html", "hint", "indicator_grid", "light_badge", "look_byline", "look_result_html", "metric_grid", "mirror_headline_items",
    "mirror_table_html", "page_head", "percent", "score_text", "sidebar_foot", "sidebar_head",
]
