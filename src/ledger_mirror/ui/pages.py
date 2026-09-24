"""The three pages. They only lay out what ``data`` computed; the only
computation triggered from a page is a look (page 3), which calls the local
model and writes no file. Every sentence comes from ``components`` or the
i18n table in ``language``; no page holds a sentence of its own.

A look is kept in the page's state (``st.session_state``), keyed by the
sentence, the interface language and the backup: whatever else is clicked
afterwards reruns the page without asking the model again (53B S-0)."""

from __future__ import annotations

from .data import table_page, trade_moments  # 57B S-2: page 2's table, newest first, a page at a time
import hashlib
from datetime import datetime, timezone
from functools import partial

import pandas as pd
import streamlit as st

from ..crowd import CrowdIndex
from ..i18n import DEFAULT_LANGUAGE, translator
from ..prices import CANDLE_COLUMNS
from . import charts, components, kline
from .data import CROWD_HORIZON, DemoData, LookError, Moments, checkup_cards, crowd_rows, checkup_details, headline_counts, mirror_rows, quadrant_frame, run_look
from .kline import asset_counts
from .state import AROUND, LISTS, OVERVIEW, SHOWN_KEY, THOUGHT_KEY, ChartState, chart_state, listed, remembered_look
from .state import pick_days, picked_days

LIST_ROWS = 9  # more rows than this: the list keeps a fixed height and scrolls
LIST_HEIGHT = 360


def page_checkup(data: DemoData, language: str = DEFAULT_LANGUAGE) -> None:
    t = translator(language)
    st.html(components.page_head(t("nav.checkup"), language))
    counts = headline_counts(data)
    st.html(components.metric_grid(components.checkup_headline_items(counts, language)))
    st.html(components.indicator_grid(checkup_cards(data.indicators, language), language))
    details = checkup_details(data.indicators)
    with st.container(key="card_details"), st.expander(t("checkup.details.title"), expanded=False):  # 57B S-5: folded away, for the expert
        st.html(components.details_note(language))
        left, right = st.columns([3, 2], gap="large")
        with left:
            st.altair_chart(charts.turnover_line(details["a2_months"], language), use_container_width=True, theme=None)
        with right:
            st.html(components.details_side(details, language))


def page_mirror(data: DemoData, language: str = DEFAULT_LANGUAGE) -> None:
    """Top to bottom (57B S-1): the three counts; your mood when you wrote and the result 30 days later; the crowd ×
    your buys and × your sells, side by side (only with the crowd's cache); the table of every trade with words."""
    t = translator(language)
    st.html(components.page_head(t("nav.mirror"), language))
    counts = headline_counts(data)
    st.html(components.metric_grid(components.mirror_headline_items(counts, language)))
    with st.container(key="card_quadrants"):
        frame = quadrant_frame(data.table, language=language)
        st.html(components.quadrants_head(frame.attrs.get("excluded", 0), language))
        st.altair_chart(charts.quadrant_bars(frame, language), use_container_width=True, theme=None)
    if data.crowd is not None and data.crowd_trades is not None:  # 54B: only with the crowd's cache; without it there is no crowd on the page
        for column, kind in zip(st.columns(2, gap="medium"), ("buy", "sell")):  # a narrow window stacks the two
            rows = crowd_rows(data.table, data.crowd_trades, kind)
            column.html(components.crowd_card(rows, kind, data.crowd.last, CROWD_HORIZON, language))
    with st.container(key="card_table"):
        st.html(components.card_head_for("mirror.table", language))
        all_fields = st.toggle(t("mirror.toggle"), value=False)
        rows = mirror_rows(data.table, data.notes, all_fields, language, moments=trade_moments(data.trades))
        shown, page, pages = table_page(rows, st.session_state.get(TABLE_PAGE_KEY, 1))
        st.session_state[TABLE_PAGE_KEY] = page
        st.html(components.mirror_table_html(shown, all_fields, language))
        if pages > 1:
            table_pager(page, pages, language)


# ---------------------------------------------------------------- page 2: the table's pager (57B S-2)

# The page of the table on screen. A key of the page's state, not a widget's: the eight-field switch, the language
# switch and a visit to another page all rerun the page, and none of them takes the table back to its first page.
TABLE_PAGE_KEY = "mirror_table_page"
TABLE_PICK_KEY = "mirror_table_pick"  # the small box that picks a page directly


def _turn(step: int, pages: int) -> None:
    st.session_state[TABLE_PAGE_KEY] = min(max(st.session_state.get(TABLE_PAGE_KEY, 1) + step, 1), pages)


def _pick() -> None:
    st.session_state[TABLE_PAGE_KEY] = st.session_state[TABLE_PICK_KEY]


def table_pager(page: int, pages: int, language: str) -> None:
    """Under the table: ‹ Previous · Page 3 of 60 · Next › · a box to pick a page. No Previous on the first page,
    no Next on the last."""
    t = translator(language)
    prev_col, where_col, next_col, _, pick_col = st.columns([1.1, 1.5, 1.1, 3.2, 1.3], vertical_alignment="center")
    prev_col.button(t("mirror.pager.prev"), key="mirror_table_prev", disabled=page <= 1, on_click=_turn, args=(-1, pages))
    where_col.html(components.pager_where(page, pages, language))
    next_col.button(t("mirror.pager.next"), key="mirror_table_next", disabled=page >= pages, on_click=_turn, args=(1, pages))
    st.session_state[TABLE_PICK_KEY] = page  # the box shows the page on screen, however it was reached
    pick_col.selectbox(
        t("mirror.pager.jump"), list(range(1, pages + 1)), format_func=lambda n: t("mirror.pager.option", page=n), key=TABLE_PICK_KEY,
        on_change=_pick, label_visibility="collapsed",
    )


def page_look(data: DemoData, model_name: str | None, language: str = DEFAULT_LANGUAGE, backup: str = "") -> None:
    """Top to bottom (55B): the input; what the sentence was read as; the main light with its ⓘ and the program's
    sentence; the horizon buttons (56B); the K-line chart; the similar moments' list; the small tables, the trades'
    and the diary's; the model's paragraph under its title (the program's sentences when it fell back to the
    template); then, folded away, the raw records — the fields, the facts, the diary's card as before (and the
    template's paragraph when it was used). The light, the tables, the chart's marks and the list follow the picked
    horizon (every one was computed with the look); what the sentence was read as and the paragraph do not."""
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
    pieces = components.look_result_html(result, language)  # the main light, fields, facts, the diary (if given), the paragraph
    light = pieces.pop(0) if result.light is not None else None
    fields, rest = pieces[0], pieces[1:]
    default = result.light.days if result.light is not None else None
    days = picked_days(st.session_state, st.session_state[SHOWN_KEY], default)
    view = result.views.get(days) if result.views else None
    if view is None:
        days = default
    elif days != default:
        light = components.light_card(view.light, language, view.block)  # the picked horizon's light; the default one is the piece as it was
    st.html(components.reading_html(result, language))
    if light is not None and data.crowd is not None:  # the crowd's mood by the main light (54B); without a cache, the page is 53's
        light_col, crowd_col = st.columns([5, 1.6], vertical_alignment="center")
        light_col.html(light)
        crowd_col.html(components.crowd_tag(data.crowd.latest(), data.now.astimezone(timezone.utc).date(), language))
    elif light is not None:
        st.html(light)
    if view is not None:
        horizon_switch(st.session_state[SHOWN_KEY], default, days, language)
    moments = view.moments if view is not None else result.moments
    if moments is not None:
        chart = chart_state(st.session_state, st.session_state[SHOWN_KEY], result)
        look_id = hashlib.sha1(repr(chart.look).encode("utf-8")).hexdigest()[:10]
        look_chart(data, moments, chart, look_id, language)
        look_list(moments, chart, look_id, language, data.crowd)
    raw, paragraph = rest[:-1], rest[-1]  # the facts and the diary's card as before; the paragraph
    block = view.block if view is not None else result.block
    journal_block = view.journal_block if view is not None else result.journal_block
    if block is not None:
        st.html(components.trades_card(block, days, language))
    if journal_block is not None:
        st.html(components.journal_card(journal_block, days, language))
    st.html(components.model_head(language))
    st.html(paragraph if result.source == "model" else components.fallback_card(result, language))
    if days != default:  # the paragraph speaks of the sentence's own horizon
        st.html(components.horizon_paragraph_note(default, days, language))
    with st.expander(t("plain.raw.title"), expanded=False):
        for piece in [fields, *raw] + ([paragraph] if result.source != "model" else []):
            st.html(piece)


# ---------------------------------------------------------------- page 3: the horizon buttons (56B S-2)


def _on_days(key: str, shown: tuple) -> None:
    pick_days(st.session_state, shown, st.session_state[key])


def horizon_switch(shown: tuple, default: int, days: int, language: str) -> None:
    """Five buttons, 1 to 120 days, the sentence's own marked; a click reruns the page with that view — nothing is
    computed, the model is not asked. The pick is kept per sentence and backup (``state.pick_days``), so a language
    switch keeps it; each language has its own buttons (the key carries the look's key), set from the pick."""
    from ..verdict import LOOK_HORIZONS

    t = translator(language)
    key = f"look_horizon_{hashlib.sha1(repr(shown).encode('utf-8')).hexdigest()[:10]}"
    if key not in st.session_state:
        st.session_state[key] = days
    st.segmented_control(
        t("horizon.label"), list(LOOK_HORIZONS), key=key, required=True, on_change=_on_days, args=(key, shown),
        format_func=lambda d: t("horizon.option_yours" if d == default else "horizon.option", days=d),
    )
    st.html(components.horizon_limit(language))


# ---------------------------------------------------------------- page 3: the K-line chart and the list (53B)


def _book_start(data: DemoData) -> datetime:
    """The book's first moment: its first trade, or its first diary entry when that is earlier."""
    moments = [data.trades["moment_utc"].min()] if not data.trades.empty else []
    if data.lookup is not None and data.lookup.journal:
        moments.append(min(at for at, _, _ in data.lookup.journal.values()))
    return min(moments) if moments else data.now


def _hourly(data: DemoData, asset: str) -> pd.DataFrame:
    market = data.chart_markets.get(asset)
    if data.store is None or market is None:
        return pd.DataFrame(columns=CANDLE_COLUMNS)
    return data.store.load(*market)


def _on_asset(chart: ChartState, key: str, mode_key: str) -> None:
    chart.pick_asset(st.session_state.get(key))
    st.session_state[key] = chart.asset  # a button clicked off is put back on
    st.session_state[mode_key] = chart.mode


def _on_mode(chart: ChartState, key: str, moments: Moments) -> None:
    chart.pick_mode(st.session_state.get(key), moments)
    st.session_state[key] = chart.mode


def _on_back(chart: ChartState, mode_key: str) -> None:
    chart.back()
    st.session_state[mode_key] = chart.mode


def _on_row(chart: ChartState, name: str, key: str, moments: Moments, asset_key: str, mode_key: str) -> None:
    picked = st.session_state[key].selection.rows
    if not picked:  # the picked row clicked off: the chart stays where it is
        return
    chart.pick_row(name, listed(moments, name)[picked[0]])
    st.session_state[asset_key] = chart.asset
    st.session_state[mode_key] = chart.mode


def look_chart(data: DemoData, moments: Moments, chart: ChartState, look_id: str, language: str) -> None:
    """The asset buttons and the switch, the chart, the lines under it. Everything was computed before;
    a click only changes ``chart`` and redraws."""
    t = translator(language)
    every = moments.trades + (moments.journal or [])
    with st.container(key="card_kline"):
        st.html(components.card_head_for("kline", language))
        if not every:
            st.html(components.kline_note("kline.none", language))
            return
        asset_key, mode_key = f"kline_asset_{look_id}", f"kline_mode_{look_id}"
        st.session_state.setdefault(asset_key, chart.asset)
        st.session_state.setdefault(mode_key, chart.mode)
        counts = dict(asset_counts(every))
        assets_col, mode_col, back_col = st.columns([6, 3, 2], vertical_alignment="center")
        assets_col.pills(
            t("kline.assets"), list(counts), format_func=lambda asset: f"{asset} {counts[asset]}", key=asset_key,
            on_change=_on_asset, args=(chart, asset_key, mode_key), label_visibility="collapsed",
        )
        mode_col.segmented_control(
            t("kline.mode"), [OVERVIEW, AROUND], format_func=lambda mode: t(f"kline.mode.{mode}"), key=mode_key, required=True,
            on_change=_on_mode, args=(chart, mode_key, moments), label_visibility="collapsed",
        )
        focused = chart.focused(moments) if chart.mode == AROUND else None
        if focused is not None:
            back_col.button(t("kline.back"), key=f"kline_back_{look_id}", on_click=_on_back, args=(chart, mode_key))
        hourly = _hourly(data, chart.asset)
        if focused is not None:
            label = components.moment_label(focused.kind, focused.price, language)
            drawn = kline.around(hourly, focused, moments.days, label, t("kline.mark.day", days=moments.days))
        else:
            drawn = kline.overview(hourly, every, chart.asset, _book_start(data), data.now)
        if drawn.candles.empty:
            st.html(components.kline_note("kline.no_candles", language, asset=chart.asset))
        else:
            st.iframe(components.kline_html(drawn, language), height=components.KLINE_HEIGHT)
        if focused is not None:
            st.html(components.focus_line(focused, language))
            if data.crowd is not None:
                st.html(components.crowd_that_day(data.crowd.on(focused.at), language))
        if drawn.capped:
            st.html(components.kline_note("kline.capped", language, total=drawn.total, shown=len(drawn.marks)))
        st.html(components.kline_note("kline.caption", language))


def look_list(moments: Moments, chart: ChartState, look_id: str, language: str, crowd: CrowdIndex | None = None) -> None:
    """Two tabs, the trades and the diary, newest first; picking a row moves the chart (``_on_row``).
    With the crowd's cache, one more column: the crowd that day."""
    t = translator(language)
    names = [name for name in LISTS if name == "trades" or moments.journal is not None]
    if not any(listed(moments, name) for name in names):
        return
    headers = components.moment_headers(moments.days, language)
    if crowd is not None:
        headers = {**headers, "crowd": t("moments.col.crowd")}
    config = {name: st.column_config.TextColumn(label, width="large" if name == "words" else None) for name, label in headers.items()}
    asset_key, mode_key = f"kline_asset_{look_id}", f"kline_mode_{look_id}"
    with st.container(key="card_moments"):
        st.html(components.card_head_for("moments", language))
        tabs = st.tabs([t(f"moments.tab.{name}", n=len(listed(moments, name))) for name in names])
        for tab, name in zip(tabs, names):
            rows = listed(moments, name)
            with tab:
                if not rows:
                    st.html(components.kline_note("moments.empty", language))
                    continue
                key = f"moments_{name}_{look_id}_{chart.nonce}"
                shown = components.moment_rows(rows, language)
                if crowd is not None:
                    shown = components.with_crowd(shown, rows, crowd, language)
                st.dataframe(
                    shown, key=key, on_select=partial(_on_row, chart, name, key, moments, asset_key, mode_key),
                    selection_mode="single-row", hide_index=True, column_config=config, height=LIST_HEIGHT if len(rows) > LIST_ROWS else "auto",
                )
