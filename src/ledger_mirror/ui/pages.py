"""The three pages. They only lay out what ``data`` computed; the only
computation triggered from a page is a look (page 3), which calls the local
model and stores nothing."""

from __future__ import annotations

import streamlit as st

from . import charts, components
from .data import DemoData, LookError, checkup_cards, checkup_details, headline_counts, mirror_rows, quadrant_frame, run_look


def page_checkup(data: DemoData) -> None:
    st.html(components.page_head("Check-up"))
    counts = headline_counts(data)
    st.html(
        components.metric_grid(
            [
                ("Decision trades", counts["decision_trades"], "trades that were your own decisions"),
                ("Trades with words", counts["with_words"], "carry a sentence you wrote"),
                ("Months covered", counts["months"], "first trade to the latest one"),
            ]
        )
    )
    st.html(components.indicator_grid(checkup_cards(data.indicators)))
    details = checkup_details(data.indicators)
    with st.container(key="card_details"):
        st.html(components.card_head("Details", "Monthly turnover month by month (Barber & Odean definition, the orange line), A6 in the liquidation definition, and the four counts behind A1."))
        left, right = st.columns([3, 2], gap="large")
        with left:
            st.altair_chart(charts.turnover_line(details["a2_months"]), use_container_width=True, theme=None)
        with right:
            st.html(components.details_side(details))


def page_mirror(data: DemoData) -> None:
    st.html(components.page_head("Mirror"))
    counts = headline_counts(data)
    st.html(
        components.metric_grid(
            [
                ("With words", counts["with_words"], "decision trades with a sentence of yours"),
                ("Silent", counts["silent"], "decision trades without one"),
                (
                    "Mean 30-day score, with words vs silent",
                    f"{components.percent(counts['mean_30d_with_words'])} · {components.percent(counts['mean_30d_silent'])}",
                    f"over {counts['due_30d_with_words']} and {counts['due_30d_silent']} trades whose 30 days have passed",
                ),
            ]
        )
    )
    with st.container(key="card_table"):
        st.html(
            components.card_head(
                "What you said, what you did, what happened next",
                "Every decision trade that carries your own words, oldest first. A score is the price move 7, 30 and 90 days later, positive when the decision turned out right.",
            )
        )
        all_fields = st.toggle("Show all eight fields", value=False)
        st.html(components.mirror_table_html(mirror_rows(data.table, data.notes, all_fields), all_fields))
    with st.container(key="card_quadrants"):
        frame = quadrant_frame(data.table)
        st.html(
            components.card_head(
                "How you felt vs what happened",
                f"Mean 30-day score by how you felt when you wrote; hollow = fewer than 3 trades. Not shown: {frame.attrs.get('excluded', 0)} trades with words whose feeling was neutral or unstated.",
            )
        )
        st.altair_chart(charts.quadrant_bars(frame), use_container_width=True, theme=None)


def page_look(data: DemoData, model_name: str | None) -> None:
    st.html(components.page_head("Look before you leap"))
    with st.container(key="card_look"):
        st.html(components.card_head("What are you thinking right now?", "Write it the way you would write it in the ledger. Nothing you type is saved."))
        thought = st.text_area("What are you thinking right now?", label_visibility="collapsed", height=110, placeholder="")
        button_col, hint_col = st.columns([1, 7], vertical_alignment="center")
        pressed = button_col.button("Look", type="primary")
        hint_col.html('<div class="lm-hint">about 30–60 seconds on this machine</div>')
    if not pressed:
        return
    with st.spinner("Reading your words, then your records…"):
        result = run_look(thought, data.table, model_name)
    if isinstance(result, LookError):
        st.warning(result.message)
        return
    st.html(components.card("In fields", "What your sentence states, field by field; a field the sentence does not state stays unstated.", components.field_rows_html(result.field_rows)))
    st.html(components.card("Facts from your records", "Counted from the trades that match the stated fields. Fewer than three matches give dates only.", components.facts_html(result.fact_lines)))
    st.html(components.accent_card(result.paragraph, result.disclaimer, f"Written by {result.source} · {result.seconds:.0f} s"))
