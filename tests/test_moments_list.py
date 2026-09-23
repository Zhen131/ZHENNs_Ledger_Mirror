"""The similar moments' list and what a click does to the chart (53B S-4): the rows (date in UTC, asset,
kind, price, the score at the light's horizon, right or wrong, the words cut at 40 characters), their heads
in both languages, the line under the chart, and the chart's state — pick a row, an asset, the switch, back.
No Streamlit: the rules are plain objects; the page only calls them."""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest

from ledger_mirror import i18n
from ledger_mirror.i18n import EN, SAME_IN_EVERY_LANGUAGE
from ledger_mirror.ui import components
from ledger_mirror.ui.data import Moment, Moments
from ledger_mirror.ui.state import AROUND, CHART_KEY, OVERVIEW, ChartState, chart_state
from tests.conftest import utc

LONG = "一二三四五六七八九十" * 4 + "多出来的字"  # 45 characters


def m(id_, at, asset="BTC", kind="buy", outcome="right", score=0.034, price=98581.98, words="追一把") -> Moment:
    return Moment(id=id_, at=at, asset=asset, kind=kind, price=price, words=words, score=score, outcome=outcome)


@pytest.fixture
def moments() -> Moments:
    trades = [m("t3", utc(2025, 10, 3, 14, 5), "ETH", "sell", "wrong", -0.021, 2345.6, LONG),
              m("t2", utc(2025, 6, 1, 9), "BTC"), m("t1", utc(2025, 2, 1, 9), "ETH", score=None, outcome="not_due")]
    journal = [m("j2", utc(2025, 9, 1), "SOL", "journal_none", "no_direction", None, 150.2, "看看"),
               m("j1", utc(2025, 3, 1), "BTC", "journal_buy", "right", 0.1, 90000.0, "要涨")]
    return Moments(days=30, trades=trades, journal=journal)


# ---------------------------------------------------------------- the rows


def test_rows_in_chinese(moments):
    rows = components.moment_rows(moments.trades + moments.journal, "zh-CN")
    assert list(rows.columns) == ["date", "asset", "kind", "price", "score", "outcome", "words"]
    assert rows.iloc[0].tolist() == ["2025-10-03 14:05", "ETH", "卖出", "2,345.6", "-2.1%", "错", "一二三四五六七八九十" * 4 + "…"]
    assert rows.iloc[1].tolist() == ["2025-06-01 09:00", "BTC", "买入", "98,582.0", "+3.4%", "对", "追一把"]
    assert rows.iloc[2, 4:6].tolist() == ["未到期", "没到期"]
    assert rows.iloc[3, 2:6].tolist() == ["日记没方向", "150.20", "—", "没方向"]  # no direction: no score at all
    assert rows.iloc[4, 2:6].tolist() == ["日记偏买", "90,000.0", "+10.0%", "对"]


def test_rows_show_utc_whatever_the_moments_offset():
    beijing = datetime(2025, 1, 20, 21, 15, tzinfo=timezone(timedelta(hours=8)))
    assert components.moment_rows([m("x", beijing)], "en").loc[0, "date"] == "2025-01-20 13:15"


def test_words_are_cut_at_40_characters():
    assert components.shorten("a" * 40) == "a" * 40 and components.shorten("a" * 41) == "a" * 40 + "…"


def test_the_heads_name_the_lights_horizon():
    assert components.moment_headers(30, "zh-CN") == {"date": "日期（UTC）", "asset": "币", "kind": "类型", "price": "价格",
                                                      "score": "30 天后", "outcome": "对错", "words": "原话"}
    assert components.moment_headers(7, "en")["score"] == "7 days later" and components.moment_headers(7, "en")["date"] == "Date (UTC)"


def test_rows_in_chinese_leak_no_english_and_carry_the_same_numbers(moments, monkeypatch):
    monkeypatch.setattr(i18n, "MISSING", set())
    every = moments.trades + moments.journal
    english = components.moment_rows(every, "en").to_csv(index=False) + "".join(components.focus_line(x, "en") for x in every)
    chinese = components.moment_rows(every, "zh-CN").to_csv(index=False) + "".join(components.focus_line(x, "zh-CN") for x in every)
    number = re.compile(r"[+-]?\d[\d,]*(?:\.\d+)?%?")
    assert Counter(number.findall(english)) == Counter(number.findall(chinese))
    shown = re.sub(r"<[^>]+>", "", chinese)  # the words on screen, not the markup around them
    leaks = [(key, part) for key, sentence in EN.items() if key not in SAME_IN_EVERY_LANGUAGE
             for part in re.split(r"\{[^}]*\}", sentence) if len(part) >= 6 and part in shown]
    assert not leaks, leaks
    assert i18n.MISSING == set()


def test_the_line_under_the_chart_carries_the_whole_sentence(moments):
    line = components.focus_line(moments.trades[0], "zh-CN")
    assert line == ('<div class="lm-kline-focus"><strong>2025-10-03 14:05 UTC · ETH · 卖出 · 2,345.6</strong>'
                    f"<span>「{LONG}」</span></div>")
    assert "“追一把”" in components.focus_line(moments.trades[1], "en")
    assert "&lt;b&gt;" in components.focus_line(m("x", utc(2025, 1, 1), words="<b>"), "en")


# ---------------------------------------------------------------- the chart's state


def test_picking_a_row_moves_the_chart_to_its_asset_around_it(moments):
    chart = ChartState(look=("s", "zh-CN", "b"), asset="BTC")
    chart.pick_row("trades", moments.trades[0])
    assert (chart.asset, chart.mode, chart.focus) == ("ETH", AROUND, ("trades", "t3"))
    assert chart.focused(moments) is moments.trades[0]
    chart.pick_row("journal", moments.journal[0])
    assert (chart.asset, chart.mode, chart.focused(moments).id) == ("SOL", AROUND, "j2")


def test_an_asset_button_shows_that_assets_overview_and_clears_the_rows(moments):
    chart = ChartState(look=(), asset="BTC")
    chart.pick_row("trades", moments.trades[0])
    chart.pick_asset("SOL")
    assert (chart.asset, chart.mode, chart.focus, chart.nonce) == ("SOL", OVERVIEW, None, 1)
    chart.pick_asset("SOL")  # the chosen button again
    chart.pick_asset(None)  # a single-choice button group reports None when the chosen one is clicked off
    assert (chart.asset, chart.nonce) == ("SOL", 1)


def test_the_switch_goes_around_the_newest_moment_of_the_asset_or_stays(moments):
    chart = ChartState(look=(), asset="ETH")
    chart.pick_mode(AROUND, moments)
    assert (chart.mode, chart.focus) == (AROUND, ("trades", "t3"))  # ETH's newest trade
    chart.pick_mode(OVERVIEW, moments)
    assert chart.mode == OVERVIEW and chart.focus == ("trades", "t3")  # the moment is remembered for the switch
    chart.pick_mode(AROUND, moments)
    assert (chart.mode, chart.focus) == (AROUND, ("trades", "t3"))
    sol = ChartState(look=(), asset="SOL")
    sol.pick_mode(AROUND, moments)
    assert (sol.mode, sol.focus) == (AROUND, ("journal", "j2"))  # no SOL trade: its diary entry
    none = ChartState(look=(), asset="ADA")
    none.pick_mode(AROUND, moments)
    assert (none.mode, none.focus) == (OVERVIEW, None)


def test_back_to_the_overview_keeps_the_asset_and_clears_the_rows(moments):
    chart = ChartState(look=(), asset="BTC")
    chart.pick_row("trades", moments.trades[0])
    chart.back()
    assert (chart.asset, chart.mode, chart.nonce) == ("ETH", OVERVIEW, 1)


def test_a_new_look_starts_at_the_overview_of_its_default_asset(moments):
    from ledger_mirror.schema import NoteFields
    from ledger_mirror.ui.data import LookResult

    def result(named):
        return LookResult(fields=NoteFields.model_validate({"assets_mentioned": named}), field_rows=[], fact_lines=[], paragraph="",
                          disclaimer="", source="model", seconds=0.0, matched=3, moments=moments)

    state: dict = {}
    first = chart_state(state, ("a", "zh-CN", "b"), result(["sol"]))
    assert (first.asset, first.mode) == ("SOL", OVERVIEW) and state[CHART_KEY] is first  # named and among the moments
    first.pick_row("trades", moments.trades[0])
    assert chart_state(state, ("a", "zh-CN", "b"), result(["sol"])) is first and first.mode == AROUND  # same look: kept
    second = chart_state(state, ("b", "zh-CN", "b"), result([]))
    assert second is not first and (second.asset, second.mode) == ("BTC", OVERVIEW)  # BTC 2, ETH 2: a tie goes by name
