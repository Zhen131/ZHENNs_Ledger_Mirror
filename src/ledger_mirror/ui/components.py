"""HTML fragments for the pages, built from plain data — no Streamlit here.

The pages hand these strings to ``st.html``. Every piece of text that comes
from the ledger (the trader's own words, asset symbols) is escaped; the
classes are defined in ``theme.CSS``.
"""

from __future__ import annotations

from html import escape

import pandas as pd

from .data import STATUS_NONE, STATUS_SMALL, EXTRA_FIELD_COLUMNS, score_text

STATUS_DOT = {STATUS_NONE: "lm-dot-none", STATUS_SMALL: "lm-dot-small"}
FIELD_LABELS = {
    "valence": "valence",
    "arousal": "arousal",
    "expectation": "expectation",
    "intent": "intent",
    "reason": "reason",
    "horizon": "horizon",
    "certainty": "certainty",
    "self_control": "self-control",
}


def sidebar_head() -> str:
    return '<div class="lm-side-eyebrow">Local-only mirror</div><div class="lm-side-title">Zhenn&#8217;s Ledger Mirror</div>'


def sidebar_foot(decision_trades: int, with_words: int) -> str:
    return (
        f'<div class="lm-side-foot">Reads one exported backup on this machine and writes nothing.<br>'
        f'{decision_trades} decision trades · {with_words} with your own words.</div>'
    )


def page_head(title: str) -> str:
    return (
        '<div class="lm-page-head"><div>'
        '<p class="lm-page-eyebrow">Encrypted ledger, mirrored locally</p>'
        f'<h1 class="lm-page-title">{escape(title)}</h1></div>'
        '<div class="lm-page-status">&#10003;&nbsp; Nothing leaves this machine</div></div>'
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


def card_head(title: str, sub: str | None = None) -> str:
    return f'<p class="lm-card-title">{escape(title)}</p>' + (f'<p class="lm-card-sub">{escape(sub)}</p>' if sub else "")


def card(title: str, sub: str | None, body: str) -> str:
    return f'<div class="lm-card">{card_head(title, sub)}<div style="margin-top:14px">{body}</div></div>'


def indicator_grid(cards: list[dict]) -> str:
    """The six check-up cards: eyebrow (name), reading, subline, n, source, status dot and word."""
    parts = []
    for item in cards:
        dot = STATUS_DOT.get(item["status"], "lm-dot-ok")
        small = " lm-small" if len(item["reading"]) > 12 else ""
        note = escape(item.get("note") or "")
        parts.append(
            '<div class="lm-card lm-metric">'
            f'<div class="lm-eyebrow">{escape(item["key"])} · {escape(item["name"])}</div>'
            f'<div class="lm-metric-value{small}">{escape(item["reading"])}</div>'
            f'<div class="lm-metric-sub">{escape(item["subline"])} · n = {item["n"]} {escape(item.get("n_label", ""))}</div>'
            f'<div class="lm-card-foot"><span>{escape(item["reference"])}</span>'
            f'<span title="{note}"><span class="lm-dot {dot}"></span>{escape(item["status"] if item["status"] != "ok" else "enough trades")}</span></div>'
            "</div>"
        )
    return f'<div class="lm-grid lm-grid-3">{"".join(parts)}</div>'


def _fmt(value: float | None, digits: int = 3) -> str:
    return "—" if value is None else f"{value:+.{digits}f}"


def details_side(details: dict) -> str:
    """The right-hand part of the Details card: A6 in the liquidation definition and A1's four counts."""
    liq, counts = details["a6_liquidation"], details["a1_counts"]
    return (
        '<table class="lm-table">'
        '<tr><th colspan="2">A6 · repurchase after a liquidation</th></tr>'
        f'<tr><td class="lm-field">after a gain</td><td class="lm-num">{_fmt(liq["after_gain"])} (n={liq["n_gain"]})</td></tr>'
        f'<tr><td class="lm-field">after a loss</td><td class="lm-num">{_fmt(liq["after_loss"])} (n={liq["n_loss"]})</td></tr>'
        '<tr><th colspan="2">A1 · the four counts behind PGR and PLR</th></tr>'
        f'<tr><td class="lm-field">realised gains</td><td class="lm-num">{counts["realized_gains"]}</td></tr>'
        f'<tr><td class="lm-field">paper gains</td><td class="lm-num">{counts["paper_gains"]}</td></tr>'
        f'<tr><td class="lm-field">realised losses</td><td class="lm-num">{counts["realized_losses"]}</td></tr>'
        f'<tr><td class="lm-field">paper losses</td><td class="lm-num">{counts["paper_losses"]}</td></tr>'
        "</table>"
    )


def _field_text(value: object) -> str:
    return "—" if value in (None, "silent") else str(value)


def _score_cell(value: float, text: str) -> str:
    if text == "not yet":
        klass = "lm-muted"
    elif value < 0:
        klass = "lm-neg"
    else:
        klass = "lm-pos"
    return f'<td class="lm-num {klass}">{escape(text)}</td>'


def mirror_table_html(rows: pd.DataFrame, all_fields: bool = False) -> str:
    """One row per trade with words: date, asset, side, source, the words, the fields, three scores."""
    field_columns = ["valence", "arousal", "intent", "reason"] + (list(EXTRA_FIELD_COLUMNS) if all_fields else [])
    head = (
        "<tr><th>Date</th><th>Asset</th><th>Side</th><th>Source</th><th>What you wrote</th>"
        + "".join(f"<th>{escape(FIELD_LABELS.get(name, name))}</th>" for name in field_columns)
        + '<th class="lm-num">7 d</th><th class="lm-num">30 d</th><th class="lm-num">90 d</th></tr>'
    )
    body = []
    for row in rows.itertuples():
        side_class = "lm-pill-buy" if row.side == "Buy" else "lm-pill-sell"
        cells = [
            f'<td class="lm-date">{escape(row.date)}</td>',
            f"<td><strong>{escape(str(row.asset))}</strong></td>",
            f'<td><span class="lm-pill {side_class}">{escape(row.side)}</span></td>',
            f'<td><span class="lm-pill lm-pill-src">{escape(str(row.source))}</span></td>',
            f'<td class="lm-words">{escape(str(row.what_you_wrote))}</td>',
        ]
        # a trade with words whose sentence was never extracted has no fields: show a dash, not "silent"
        cells += [f'<td class="lm-field">{escape(_field_text(getattr(row, name)))}</td>' for name in field_columns]
        cells += [_score_cell(getattr(row, f"score_{n}d"), getattr(row, f"score_{n}d_text")) for n in (7, 30, 90)]
        body.append("<tr>" + "".join(cells) + "</tr>")
    if not body:
        body.append(f'<tr><td colspan="{8 + len(field_columns)}" class="lm-muted">No trade carries your own words yet.</td></tr>')
    return f'<div style="overflow-x:auto"><table class="lm-table">{head}{"".join(body)}</table></div>'


def field_rows_html(rows: list[dict]) -> str:
    body = "".join(
        f'<tr><td class="lm-field">{escape(FIELD_LABELS.get(r["field"], r["field"]))}</td>'
        f'<td>{escape(r["value"])}</td><td class="lm-muted">{escape(r["evidence"])}</td></tr>'
        for r in rows
    )
    return f'<table class="lm-table"><tr><th>Field</th><th>Value</th><th>Evidence, word for word</th></tr>{body}</table>'


def facts_html(lines: list[str]) -> str:
    return f'<pre class="lm-mono">{escape(chr(10).join(lines))}</pre>'


def accent_card(paragraph: str, disclaimer: str, byline: str) -> str:
    paragraphs = "".join(f"<p>{escape(part.strip())}</p>" for part in paragraph.split("\n\n") if part.strip())
    return (
        f'<div class="lm-accent-card">{paragraphs}'
        f'<p class="lm-disclaimer">{escape(disclaimer)}</p><p class="lm-byline">{escape(byline)}</p></div>'
    )


def percent(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:+.1f}%"


__all__ = [
    "accent_card", "card", "card_head", "details_side", "facts_html", "field_rows_html", "indicator_grid",
    "metric_grid", "mirror_table_html", "page_head", "percent", "score_text", "sidebar_foot", "sidebar_head",
]
