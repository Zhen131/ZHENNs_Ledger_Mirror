"""The three pages. They only lay out what ``data`` computed; the only
computation triggered from a page is a look (page 3), which calls the local
model and writes no file. Every sentence comes from ``components`` or the
i18n table in ``language``; no page holds a sentence of its own.

A look is kept in the page's state (``st.session_state``), keyed by the
sentence, the interface language and the backup: whatever else is clicked
afterwards reruns the page without asking the model again (53B S-0)."""

from __future__ import annotations

import streamlit as st

from ..i18n import DEFAULT_LANGUAGE, translator
from . import charts, components
from .data import DemoData, LookError, checkup_cards, checkup_details, headline_counts, mirror_rows, quadrant_frame, run_look
from .state import THOUGHT_KEY, remembered_look


def page_checkup(data: DemoData, language: str = DEFAULT_LANGUAGE) -> None:
    t = translator(language)
    st.html(components.page_head(t("nav.checkup"), language))
    counts = headline_counts(data)
    st.html(components.metric_grid(components.checkup_headline_items(counts, language)))
    st.html(components.indicator_grid(checkup_cards(data.indicators, language), language))
    details = checkup_details(data.indicators)
    with st.container(key="card_details"):
        st.html(components.card_head_for("checkup.details", language))
        left, right = st.columns([3, 2], gap="large")
        with left:
            st.altair_chart(charts.turnover_line(details["a2_months"], language), use_container_width=True, theme=None)
        with right:
            st.html(components.details_side(details, language))


def page_mirror(data: DemoData, language: str = DEFAULT_LANGUAGE) -> None:
    t = translator(language)
    st.html(components.page_head(t("nav.mirror"), language))
    counts = headline_counts(data)
    st.html(components.metric_grid(components.mirror_headline_items(counts, language)))
    with st.container(key="card_table"):
        st.html(components.card_head_for("mirror.table", language))
        all_fields = st.toggle(t("mirror.toggle"), value=False)
        st.html(components.mirror_table_html(mirror_rows(data.table, data.notes, all_fields, language), all_fields, language))
    with st.container(key="card_quadrants"):
        frame = quadrant_frame(data.table, language=language)
        st.html(components.card_head_for("mirror.quadrants", language, excluded=frame.attrs.get("excluded", 0)))
        st.altair_chart(charts.quadrant_bars(frame, language), use_container_width=True, theme=None)


def page_look(data: DemoData, model_name: str | None, language: str = DEFAULT_LANGUAGE, backup: str = "") -> None:
    t = translator(language)
    st.html(components.page_head(t("nav.look"), language))
    with st.container(key="card_look"):
        st.html(components.card_head_for("look.input", language))
        thought = st.text_area(t("look.input.title"), label_visibility="collapsed", height=110, placeholder="", key=THOUGHT_KEY)
        button_col, hint_col = st.columns([1, 7], vertical_alignment="center")
        pressed = button_col.button(t("look.button"), type="primary")
        hint_col.html(components.hint(language))

    def compute():
        with st.spinner(t("look.spinner")):
            return run_look(thought, data.table, model_name, language=language, journal=data.journal, lookup=data.lookup)

    result = remembered_look(st.session_state, thought, pressed, language, backup, compute)
    if result is None:
        return
    if isinstance(result, LookError):
        st.warning(result.message)
        return
    for piece in components.look_result_html(result, language):  # the main light, fields, facts, the diary (if given), the paragraph
        st.html(piece)
