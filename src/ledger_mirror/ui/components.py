"""HTML fragments for the pages, built from plain data — no Streamlit here.

The pages hand these strings to ``st.html``. Every piece of text that comes
from the ledger (the trader's own words, asset symbols) is escaped; the
classes are defined in ``theme.CSS``. Every sentence comes from the i18n
table in the language the page was asked for; nothing here holds a sentence
of its own.
"""

from __future__ import annotations

import json
import math
from datetime import timezone
from html import escape
from pathlib import Path

import pandas as pd

from ..i18n import DEFAULT_LANGUAGE, field_label, text, translator, value_label
from .chartlib import library_js
from .data import STATUS_NONE, STATUS_OK, STATUS_SMALL, EXTRA_FIELD_COLUMNS, SCORE_HORIZONS, score_text
from .kline import ChartData, price_text
from .theme import ACCENT_STRONG, BORDER, DANGER, FONT_STACK, MUTED, SHELL, SUCCESS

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


def simulated_banner(language: str = DEFAULT_LANGUAGE) -> str:
    """The strip on top of every page when the ledger is simulated (53B S-6)."""
    return f'<div class="lm-banner-simulated">{escape(text(language, "banner.simulated"))}</div>'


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


# ---------------------------------------------------------------- the ⓘ on pages 1 and 2 (57B)


def info_tip(rows: list[tuple[str | None, str]], place: str = "title", language: str = DEFAULT_LANGUAGE) -> str:
    """A small round ⓘ; resting the mouse on it, or reaching it with the keyboard, opens a box of ``rows``: each a
    name in bold (or None) and its text. Plain CSS (``.lm-info`` in theme.CSS), no script. ``place`` is ``title`` for a
    mark right after a card's title, ``corner`` for a mark in a card's top-right corner. Either way the box opens
    across the card that holds the mark, so it never leaves the card, nor the screen on a phone."""
    items = "".join(
        '<span class="lm-info-row">' + (f"<strong>{escape(name)}</strong>" if name else "") + f"{escape(value)}</span>" for name, value in rows
    )
    return (
        f'<span class="lm-info lm-info-{place}" tabindex="0" aria-label="{escape(text(language, "info.label"))}">'
        f'<span class="lm-info-mark" aria-hidden="true">i</span><span class="lm-info-box" role="tooltip">{items}</span></span>'
    )


def card_head_info(title: str, sub: str | None, info: str) -> str:
    """``card_head`` with an ⓘ right after the title; the title's own element is ``card_head``'s, unchanged."""
    return f'<p class="lm-card-title">{escape(title)}</p>{info}' + (f'<p class="lm-card-sub">{escape(sub)}</p>' if sub else "")


def quadrants_head(excluded: int, language: str = DEFAULT_LANGUAGE) -> str:
    """The head of page 2's mood chart (57B S-3): the plain title and subtitle, the ⓘ with the literature's terms."""
    t = translator(language)
    info = info_tip([(None, t("mirror.quadrants.info"))], "title", language)
    return card_head_info(t("mirror.quadrants.title"), t("mirror.quadrants.sub", excluded=excluded), info)


def indicator_grid(cards: list[dict], language: str = DEFAULT_LANGUAGE) -> str:
    """The six check-up cards (57B S-5): the key; the question for a title; the academic name in small grey
    print; the reading; the reading in everyday words; how many it rests on, the status dot and word. First in the
    card, floated to its top-right corner, an ⓘ: the academic name, the source, how it is worked out (the old
    subline), how to read it."""
    t = translator(language)
    parts = []
    for item in cards:
        dot = STATUS_DOT.get(item["status"], "lm-dot-ok")
        small = " lm-small" if len(item["reading"]) > 12 else ""
        note = escape(item.get("note") or "")
        status_word = text(language, STATUS_KEYS.get(item["status"], "status.ok"))
        info = info_tip(
            [(t("indicator.info.academic"), item["name"]), (t("indicator.info.source"), item["reference"]),
             (t("indicator.info.how"), item["how"]), (t("indicator.info.read"), item["read"])],
            "corner", language,
        )
        parts.append(
            f'<div class="lm-card lm-metric lm-indicator">{info}'
            f'<div class="lm-eyebrow">{escape(item["key"])}</div>'
            f'<div class="lm-indicator-question">{escape(item["question"])}</div>'
            f'<div class="lm-indicator-academic">{escape(item["academic"])}</div>'
            f'<div class="lm-metric-value{small}">{escape(item["reading"])}</div>'
            f'<div class="lm-indicator-plain">{escape(item["plain"])}</div>'
            f'<div class="lm-card-foot"><span>{escape(item["n_line"])}</span>'
            f'<span title="{note}"><span class="lm-dot {dot}"></span>{escape(status_word)}</span></div>'
            "</div>"
        )
    return f'<div class="lm-grid lm-grid-3">{"".join(parts)}</div>'


def details_note(language: str = DEFAULT_LANGUAGE) -> str:
    """Inside page 1's folded Details (57B S-5): what the chart and the table beside it are."""
    return f'<p class="lm-card-sub">{escape(text(language, "checkup.details.sub"))}</p>'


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


def pager_where(page: int, pages: int, language: str = DEFAULT_LANGUAGE) -> str:
    """Between the table's two buttons (57B S-2): ``Page 3 of 60``."""
    return f'<p class="lm-pager-where">{escape(text(language, "mirror.pager.where", page=page, pages=pages))}</p>'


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
    """Page 3's result, top to bottom: the main light (55B: with its ⓘ and the program's sentence under it); the
    fields; the facts; the diary's card when a diary was given (with its own light); the paragraph. ``result`` is a
    ``LookResult``. The fields, facts, diary and paragraph cards are the same HTML as before 55."""
    pieces = []
    if result.light is not None:
        pieces.append(light_card(result.light, language, result.block))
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


# ---------------------------------------------------------------- page 3 said plainly (55B S-3 to S-6)

PLAIN_COLUMNS = ("days", "due", "right", "share", "mean", "worst", "best")  # ``i18n``: plain.col.<name>
PLAIN_DAYS = (7, 30, 90)  # the small table's rows; the light's own horizon is added when it is 1 or 120 days


def _share_of(right: int, due: int) -> str:
    return f"{right / due * 100:.1f}%" if due else "—"


def reading_html(result, language: str = DEFAULT_LANGUAGE) -> str:
    """55B S-3, under the input: what the mirror read the sentence as, one tag per field it states. The fields the
    similar trades were found by are solid; the ones stated but left out to find any are dashed, with why; the
    horizon stands apart, since it only picks how far ahead the light looks. Fields not stated are not shown."""
    t = translator(language)

    def tag(name: str, value: str, klass: str) -> str:
        return f'<span class="lm-tag {klass}">{escape(field_label(language, name))}{escape(t("plain.read.sep"))}{escape(value_label(language, name, value))}</span>'

    parts = [f'<span class="lm-read-title">{escape(t("plain.read.title"))}</span>']
    if not result.stated and result.said is None:
        parts.append(f'<span class="lm-read-note">{escape(t("facts.now_nothing"))}</span>')
    parts += [tag(name, value, "lm-tag-used") for name, value in result.stated.items() if name in result.matched_on]
    left = [tag(name, value, "lm-tag-left") for name, value in result.stated.items() if name not in result.matched_on]
    if left:
        note = t("plain.read.relaxed") if result.matched_on else t("plain.read.unmatched")
        parts.append(f'<span class="lm-read-group">{"".join(left)}<span class="lm-read-note">{escape(note)}</span></span>')
    if result.said is not None:
        parts.append(f'<span class="lm-read-group lm-read-horizon">{tag("horizon", result.said, "lm-tag-horizon")}'
                     f'<span class="lm-read-note">{escape(t("plain.read.horizon"))}</span></span>')
    return f'<div class="lm-read">{"".join(parts)}</div>'


def conclusion(light, area: str = "look", language: str = DEFAULT_LANGUAGE) -> str:
    """55B S-4, the sentence under a light, every number the light's own: how many like this one have a score at
    its horizon and how many of those turned out right; the same for all your usual. Too few: it says so and stops.
    ``area`` is ``look`` for the trades' light, ``journal`` for the diary's."""
    t = translator(language)
    kind = light.kind if area == "look" else f"journal_{light.kind}"
    if light.level == "too_few":
        return t(f"plain.too_few.{kind}", days=light.days, due=light.group_due)
    usual = light.usual
    return t(f"plain.conclusion.{kind}", days=light.days, due=light.group_due, right=light.group_right, share=_share_of(light.group_right, light.group_due),
             usual_due=usual.due, usual_right=usual.right, usual_share=_share_of(usual.right, usual.due))


def only_the_other_kind(block) -> str | None:
    """The other type, when the similar ones hold none of the main light's type and some of the other (55B 第五节
    S-12): the light follows the sentence's intent, the table below shows only what is there. None otherwise."""
    if block is None or not block.kinds or block.main in block.kinds:
        return None
    return next(iter(block.kinds))


def conclusion_for(light, block, area: str = "look", language: str = DEFAULT_LANGUAGE) -> str:
    """``conclusion``; but when the similar ones hold none of the light's type, only the other, one sentence that says
    so and why there is no verdict — instead of "only 0 like this one" over a table of the other type. The light
    and the numbers are untouched."""
    other = only_the_other_kind(block)
    if other is None:
        return conclusion(light, area, language)
    t = translator(language)
    if area == "journal":
        return t("plain.only_other.journal", main=t(f"plain.lean.{light.kind}"), other=t(f"plain.lean.{other}"), n=block.kinds[other].n)
    return t("plain.only_other.trades", main=t(f"verdict.kind.{light.kind}"), other=t(f"verdict.kind.{other}"), n=block.kinds[other].n)


def how_judged(kind: str, language: str = DEFAULT_LANGUAGE) -> str:
    """55B S-4: the small ⓘ by the main light; since the 9-24 patch (第五节 S-10) the very mark of pages 1 and 2
    (``info_tip``): its box opens across the light's card, on hover or keyboard focus, in CSS alone."""
    from ..verdict import DRAWS, TAIL

    t = translator(language)
    return info_tip([(None, t("plain.how.text", kind=t(f"verdict.kind.{kind}"), draws=DRAWS, tail=f"{TAIL * 100:g}%"))], "title", language)


def light_card(light, language: str = DEFAULT_LANGUAGE, block=None) -> str:
    """The main light's card: the badge, the ⓘ beside it, the program's sentence under it. ``block`` (the trades'
    ``data.Block``) lets the sentence say so when the similar trades hold none of the light's type (第五节 S-12)."""
    return (
        f'<div class="lm-card lm-light-card">{light_badge(light.level, light.kind, light.days, "look", language)}{how_judged(light.kind, language)}'
        f'<p class="lm-conclusion">{escape(conclusion_for(light, block, "look", language))}</p></div>'
    )


def horizon_table(numbers, days: int, language: str = DEFAULT_LANGUAGE) -> str:
    """55B S-5: one type's small table — a row per horizon (7, 30, 90, and the light's 1 or 120), the light's row
    marked; a horizon with none due shows 0 and dashes. ``numbers`` is a ``data.KindNumbers``. On a phone the table
    scrolls sideways inside its card rather than pushing the page wider (56B S-4)."""
    t = translator(language)
    head = "".join(f"<th>{escape(t(f'plain.col.{name}'))}</th>" if name == "days" else f'<th class="lm-num">{escape(t(f"plain.col.{name}"))}</th>'
                   for name in PLAIN_COLUMNS)
    rows = []
    for row_days in sorted(set(PLAIN_DAYS) | {days}):
        h = numbers.horizons.get(row_days)
        if h is None:
            cells = '<td class="lm-num">0</td>' + '<td class="lm-num lm-muted">—</td>' * 5
        else:
            cells = (f'<td class="lm-num">{h.due}</td><td class="lm-num">{h.right}</td><td class="lm-num">{_share_of(h.right, h.due)}</td>'
                     + "".join(_score_cell(value, percent(value)) for value in (h.mean, h.worst, h.best)))
        marked = ' class="lm-plain-on"' if row_days == days else ""
        rows.append(f'<tr{marked}><td class="lm-field">{escape(t("plain.row", days=row_days))}</td>{cells}</tr>')
    return f'<div class="lm-plain-wrap"><table class="lm-table lm-plain-table"><tr>{head}</tr>{"".join(rows)}</table></div>'


def usual_line(light, key: str, language: str = DEFAULT_LANGUAGE) -> str:
    """The line under a small table: your usual of that type at the light's horizon. ``key`` is ``buy``, ``sell``,
    ``journal_buy`` or ``journal_sell``."""
    t = translator(language)
    usual = light.usual
    if usual.due == 0:
        area = "journal" if key.startswith("journal_") else "verdict"
        sentence = t(f"{area}.usual_none", kind=t(f"{area}.kind.{light.kind}"), days=light.days)
    else:
        sentence = t(f"plain.usual.{key}", days=light.days, due=usual.due, right=usual.right, share=_share_of(usual.right, usual.due), mean=percent(usual.mean))
    return f'<p class="lm-plain-usual">{escape(sentence)}</p>'


def block_count(block, area: str = "look", language: str = DEFAULT_LANGUAGE) -> str | None:
    """The line over the small tables: how many similar ones of each type, and how many too recent to score.
    None below the group's minimum (the old line with their dates is shown instead)."""
    t = translator(language)
    if block.matched < block.min_group:
        return None
    buys, sells = (block.kinds[kind].n if kind in block.kinds else 0 for kind in ("buy", "sell"))
    if area == "journal":
        line = t("plain.count.journal", n=block.matched, buy=buys, sell=sells, neither=block.neither)
    elif buys and sells:
        line = t("plain.count.both", n=block.matched, buy=buys, sell=sells)
    else:
        line = t("plain.count.buy" if buys else "plain.count.sell", n=block.matched)
    too_recent = sum(numbers.too_recent for numbers in block.kinds.values())
    if too_recent:
        line += t("punct.sentence") + t(f"plain.too_recent.{'journal' if area == 'journal' else 'trades'}", n=too_recent)
    return line


def block_body(block, days: int, area: str = "look", language: str = DEFAULT_LANGUAGE) -> str:
    """The small tables, one per type (the main light's first), each with your usual under it. Fewer similar
    ones than the group's minimum: the old line with their dates, no table; none: the old line saying so."""
    t = translator(language)
    area_keys = "journal" if area == "journal" else "facts"
    if block.matched == 0:
        return f'<p class="lm-plain-line">{escape(t(f"{area_keys}.none"))}</p>'
    if block.matched < block.min_group:
        few = t(f"{area_keys}.few", n=block.matched, fields=block.fields, dates=t("punct.list").join(block.dates), min_group=block.min_group)
        return f'<p class="lm-plain-line">{escape(few)}</p>'
    count = f'<p class="lm-plain-line">{escape(block_count(block, area, language))}</p>'
    kinds = sorted(block.kinds, key=lambda kind: kind != block.main)
    parts = []
    for kind in kinds:
        key = kind if area == "look" else f"journal_{kind}"
        caption = f'<p class="lm-plain-kind">{escape(t(f"plain.kind.{key}"))}</p>' if len(kinds) > 1 else ""
        parts.append(caption + horizon_table(block.kinds[kind], days, language) + usual_line(block.lights[kind], key, language))
    return count + "".join(parts)


def trades_card(block, days: int, language: str = DEFAULT_LANGUAGE) -> str:
    """55B S-5: the trades' small tables, under the chart and the list."""
    return card(text(language, "plain.trades.title"), text(language, "look.facts.sub"), block_body(block, days, "look", language))


def journal_card(block, days: int, language: str = DEFAULT_LANGUAGE) -> str:
    """55B S-5: the diary's small tables, titled as before, with its own light and the program's sentence over them."""
    light = block.lights[block.main]
    head = light_badge(light.level, light.kind, light.days, "journal", language) + f'<p class="lm-conclusion">{escape(conclusion_for(light, block, "journal", language))}</p>'
    return card(text(language, "journal.title"), text(language, "journal.sub"), head + block_body(block, days, "journal", language))


def model_head(language: str = DEFAULT_LANGUAGE) -> str:
    """55B S-6: the title over the model's paragraph."""
    return f'<p class="lm-model-title">{escape(text(language, "plain.model.title"))}</p>'


def fallback_card(result, language: str = DEFAULT_LANGUAGE) -> str:
    """55B S-6: when the paragraph fell back to the template, the page says so in one line and gives the program's
    sentences — the trades', then the diary's — instead of the long template (which stays in the folded records)."""
    sentences = [text(language, "plain.model.fallback")]
    if result.light is not None:
        sentences.append(conclusion_for(result.light, result.block, "look", language))
    if result.journal_light is not None:
        sentences.append(conclusion_for(result.journal_light, result.journal_block, "journal", language))
    return accent_card("\n\n".join(sentences), result.disclaimer, look_byline(result.source, result.seconds, language))


def horizon_limit(language: str = DEFAULT_LANGUAGE) -> str:
    """56B: the grey line under the horizon buttons — how far this prototype scores."""
    return f'<p class="lm-horizon-note">{escape(text(language, "horizon.limit"))}</p>'


def horizon_paragraph_note(said: int, days: int, language: str = DEFAULT_LANGUAGE) -> str:
    """56B: under the model's paragraph when another horizon is picked — the paragraph speaks of the sentence's own."""
    return f'<p class="lm-horizon-note">{escape(text(language, "horizon.paragraph", said=said, days=days))}</p>'


def hint(language: str = DEFAULT_LANGUAGE) -> str:
    return f'<div class="lm-hint">{escape(text(language, "look.hint"))}</div>'


def percent(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:+.1f}%"


# ---------------------------------------------------------------- page 3: the K-line chart (53B S-3)

KLINE_GLUE = Path(__file__).resolve().parent / "static" / "kline_chart.js"
KLINE_HEIGHT = 420  # CSS pixels; the width follows the page, a phone's too


def _rgba(colour: str, alpha: float) -> str:
    """A theme colour made lighter by transparency: the candles are a shade paler than the marks on them."""
    red, green, blue = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({red}, {green}, {blue}, {alpha})"


def _precision(candles: pd.DataFrame) -> int:
    """Decimals on the price axis, as ``kline.price_text`` writes prices: 1 from a thousand, 2 from one, 4 significant below."""
    if candles.empty:
        return 2
    size = abs(float(candles["close"].median()))
    if size >= 1000:
        return 1
    if size >= 1 or size == 0:
        return 2
    return 3 - math.floor(math.log10(size))


def moment_label(kind: str, price: float | None, language: str = DEFAULT_LANGUAGE) -> str:
    """The words on the chosen moment's mark: ``Buy · 2,345.6``, ``Diary · leaning buy``."""
    return text(language, f"kline.mark.{kind}", price=price_text(price))


def kline_spec(chart: ChartData, language: str = DEFAULT_LANGUAGE) -> dict:
    """What the chart's script reads: the candles, the marks, the price line, the colours. Plain JSON types only."""
    precision = _precision(chart.candles)
    return {
        "candles": [
            {"time": int(row.time), "open": float(row.open), "high": float(row.high), "low": float(row.low), "close": float(row.close)}
            for row in chart.candles.itertuples()
        ],
        "marks": [
            {"time": int(mark.time), "position": mark.position, "shape": mark.shape, "color": mark.color, "id": mark.id, "text": mark.text, "size": mark.size}
            for mark in chart.marks
        ],
        "priceLine": {"price": float(chart.price), "color": ACCENT_STRONG} if chart.mode == "around" and chart.price is not None else None,
        "intraday": chart.mode == "around",
        "precision": precision,
        "minMove": 10 ** -precision,
        "locale": "zh-CN" if language == "zh-CN" else "en-US",
        "font": FONT_STACK,
        "colors": {
            "background": SHELL,
            "text": MUTED,
            "grid": _rgba(BORDER, 0.45),
            "border": BORDER,
            "up": _rgba(SUCCESS, 0.42),
            "down": _rgba(DANGER, 0.42),
            "upEdge": _rgba(SUCCESS, 0.62),
            "downEdge": _rgba(DANGER, 0.62),
        },
    }


def _script_text(value: str) -> str:
    """Text safe inside a <script> element: nothing in it can close the element."""
    return value.replace("</", "<\\/")


def kline_html(chart: ChartData, language: str = DEFAULT_LANGUAGE, height: int = KLINE_HEIGHT) -> str:
    """The chart as one HTML document for an iframe: the library's text, the data, the script that draws it.
    No ``src``, no ``href`` to fetch: everything is in the page, and nothing goes back to Python."""
    data = _script_text(json.dumps(kline_spec(chart, language), ensure_ascii=False, separators=(",", ":")))
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        f"<style>html,body{{margin:0;padding:0;background:{SHELL};overflow:hidden}}"
        f"#kline{{position:relative;width:100%;height:{height}px}}"
        f".lm-kline-corner{{position:absolute;top:6px;left:10px;z-index:3;font:600 11px/1 {FONT_STACK};"
        f"letter-spacing:0.08em;color:{MUTED};pointer-events:none}}</style></head>"
        '<body><div id="kline"><div class="lm-kline-corner">UTC</div></div>'
        f"<script>{_script_text(library_js())}</script>"
        f'<script type="application/json" id="kline-data">{data}</script>'
        f"<script>{_script_text(KLINE_GLUE.read_text(encoding='utf-8'))}</script>"
        "</body></html>"
    )


def kline_note(key: str, language: str = DEFAULT_LANGUAGE, **values: object) -> str:
    """A line under (or instead of) the chart: the caption, the cap, no moment, no candles."""
    return f'<p class="lm-kline-note">{escape(text(language, key, **values))}</p>'


def _when(moment) -> str:
    return f"{moment.at.astimezone(timezone.utc):%Y-%m-%d %H:%M}"


def focus_line(moment, language: str = DEFAULT_LANGUAGE) -> str:
    """Under the chart, around one moment: when (UTC), which asset, what kind, at what price — then your words in full."""
    t = translator(language)
    head = f"{_when(moment)} UTC · {moment.asset} · {t(f'moment.kind.{moment.kind}')} · {price_text(moment.price)}"
    words = f'{t("punct.open_quote")}{moment.words}{t("punct.close_quote")}' if moment.words else ""
    return f'<div class="lm-kline-focus"><strong>{escape(head)}</strong>' + (f"<span>{escape(words)}</span>" if words else "") + "</div>"


# ---------------------------------------------------------------- the crowd's mood (54B S-3)


def mood_text(mood, language: str = DEFAULT_LANGUAGE) -> str:
    """``Greed 71`` / ``贪婪 71``: the provider's level in the interface language and the day's number; for a day
    the index lacks, the language's "none"."""
    if mood is None:
        return text(language, "crowd.none")
    return f"{text(language, f'crowd.level.{mood.level}')} {mood.value}"


def crowd_tag(mood, today, language: str = DEFAULT_LANGUAGE) -> str:
    """The small tag by the main light: today's crowd, or — when the cache stops earlier — the last day's, dated."""
    t = translator(language)
    if mood.day == today:
        label = t("crowd.today", mood=mood_text(mood, language))
    else:
        label = t("crowd.on_day", day=f"{mood.day.month}-{mood.day.day}", mood=mood_text(mood, language))
    return f'<div class="lm-crowd-tag" title="{escape(t("crowd.source"))}"><span class="lm-crowd-dot lm-crowd-{mood.level}"></span>{escape(label)}</div>'


def crowd_that_day(mood, language: str = DEFAULT_LANGUAGE) -> str:
    """Under the chart around one moment: the crowd's mood of its UTC date."""
    return f'<p class="lm-kline-note">{escape(text(language, "crowd.that_day", mood=mood_text(mood, language)))}</p>'


def crowd_card(rows: list[dict], kind: str, last, days: int, language: str = DEFAULT_LANGUAGE) -> str:
    """Page 2's card for one kind (``buy`` or ``sell``): the five levels, your usual, the days without an index."""
    t = translator(language)
    head = (
        f"<tr><th>{escape(t('crowd.col.level'))}</th><th class=\"lm-num\">{escape(t('crowd.col.n'))}</th>"
        f"<th class=\"lm-num\">{escape(t('crowd.col.due', days=days))}</th><th class=\"lm-num\">{escape(t('crowd.col.share'))}</th>"
        f"<th class=\"lm-num\">{escape(t('crowd.col.mean'))}</th></tr>"
    )
    body = []
    for row in rows:
        key = row["row"]
        if key in ("usual", "missing"):
            name, klass = t(f"crowd.row.{key}"), ' class="lm-crowd-total"'
        else:
            name, klass = t(f"crowd.level.{key}"), ""
        dot = "" if key in ("usual", "missing") else f'<span class="lm-crowd-dot lm-crowd-{key}"></span>'
        share = "—" if row["share"] is None else f"{row['share'] * 100:.1f}%"
        body.append(
            f"<tr{klass}><td class=\"lm-field\">{dot}{escape(name)}</td><td class=\"lm-num\">{row['n']}</td><td class=\"lm-num\">{row['due']}</td>"
            f"<td class=\"lm-num\">{share}</td>{_score_cell(math.nan if row['mean'] is None else row['mean'], percent(row['mean']))}</tr>"
        )
    table = f'<table class="lm-table lm-crowd-table">{head}{"".join(body)}</table>'
    # 57B S-4: a shorter subtitle; where the index comes from and how far the cache goes sit behind the ⓘ
    info = info_tip([(None, t("mirror.crowd.info", last=last.isoformat()))], "title", language)
    return f'<div class="lm-card">{card_head_info(t(f"crowd.{kind}.title"), t(f"crowd.{kind}.sub", days=days), info)}<div style="margin-top:14px">{table}</div></div>'


def with_crowd(rows: pd.DataFrame, moments: list, index, language: str = DEFAULT_LANGUAGE) -> pd.DataFrame:
    """The list's rows with one more column, the crowd that day, before the words."""
    frame = rows.copy()
    frame.insert(frame.columns.get_loc("words"), "crowd", [mood_text(index.on(m.at), language) for m in moments])
    return frame


# ---------------------------------------------------------------- page 3: the similar moments' list (53B S-4)

WORDS_SHOWN = 40  # characters of your words in a row; the whole sentence is under the chart once the row is picked
MOMENT_COLUMNS = ("date", "asset", "kind", "price", "score", "outcome", "words")


def shorten(words: str, limit: int = WORDS_SHOWN) -> str:
    return words if len(words) <= limit else words[:limit] + "…"


def moment_rows(moments: list, language: str = DEFAULT_LANGUAGE) -> pd.DataFrame:
    """One row per similar moment, in the order given (newest first): date (UTC), asset, kind, price,
    the score at the light's horizon, right or wrong, the words (cut at 40 characters)."""
    t = translator(language)
    rows = [
        {
            "date": _when(m),
            "asset": m.asset,
            "kind": t(f"moment.kind.{m.kind}"),
            "price": price_text(m.price),
            "score": "—" if m.outcome == "no_direction" else score_text(m.score, language),
            "outcome": t(f"moment.outcome.{m.outcome}"),
            "words": shorten(m.words),
        }
        for m in moments
    ]
    return pd.DataFrame(rows, columns=list(MOMENT_COLUMNS))


def moment_headers(days: int, language: str = DEFAULT_LANGUAGE) -> dict[str, str]:
    """The list's column heads; the score's names the light's horizon."""
    t = translator(language)
    return {name: t(f"moments.col.{name}", days=days) for name in MOMENT_COLUMNS}


__all__ = [
    "accent_card", "card", "card_for", "card_head", "card_head_for", "checkup_headline_items", "details_side", "facts_html",
    "field_rows_html", "hint", "indicator_grid", "light_badge", "look_byline", "look_result_html", "metric_grid", "mirror_headline_items",
    "mirror_table_html", "page_head", "percent", "score_text", "sidebar_foot", "sidebar_head",
    "crowd_card", "crowd_tag", "crowd_that_day", "focus_line", "mood_text", "simulated_banner", "with_crowd", "kline_html", "kline_note", "kline_spec", "moment_headers", "moment_label", "moment_rows", "shorten",
]
