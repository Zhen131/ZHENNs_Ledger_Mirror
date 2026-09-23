"""The K-line chart's arithmetic (53B S-2, P-4, P-5): daily and 4-hour candles from hourly ones, one mark
per similar moment, the two windows, which asset, the cap of 40. Injected fake candles, every expected
number worked out by hand in the comments. No Streamlit, no model."""

from __future__ import annotations

from datetime import timedelta

import pandas as pd
import pytest

from ledger_mirror.prices import CANDLE_COLUMNS, HOUR_MS, to_ms
from ledger_mirror.ui import kline
from ledger_mirror.ui.data import Moment
from ledger_mirror.ui.theme import DANGER, MUTED, SUCCESS
from tests.conftest import utc

T0 = utc(2025, 1, 1)  # a UTC midnight
DAY1, DAY2, DAY3 = 1735689600, 1735776000, 1735862400  # 2025-01-01/02/03 00:00 UTC in seconds


def hours(count: int, start=T0, spike_at: int = 5, dip_at: int = 30) -> pd.DataFrame:
    """Hour i: open 100+i, close 100+i+0.5, high 100+i+2, low 100+i-1; hour 5's high is 200, hour 30's low is 50.
    ``open_time_ms`` is a float, as the cache CSV holds it, and the rows come shuffled."""
    rows = []
    for i in range(count):
        high = 200.0 if i == spike_at else 100.0 + i + 2
        low = 50.0 if i == dip_at else 100.0 + i - 1
        rows.append([float(to_ms(start) + i * HOUR_MS), 100.0 + i, high, low, 100.0 + i + 0.5, 1.0])
    frame = pd.DataFrame(rows, columns=CANDLE_COLUMNS)
    return frame.sample(frac=1.0, random_state=3).reset_index(drop=True)


def moment(at, kind="buy", outcome="right", asset="BTC", price=100.0, id_="m") -> Moment:
    return Moment(id=id_, at=at, asset=asset, kind=kind, price=price, words="", score=None, outcome=outcome)


# ---------------------------------------------------------------- candles


def test_daily_candles_are_utc_days_first_open_last_close_extremes():
    candles = kline.daily(hours(50))  # hours 0..49: two whole days and two hours of the third
    assert list(candles["time"]) == [DAY1, DAY2, DAY3]
    # day 1 = hours 0..23: open 100, close 123.5, high = hour 5's spike 200, low = hour 0's 99
    # day 2 = hours 24..47: open 124, close 147.5, high 147+2 = 149, low = hour 30's dip 50
    # day 3 = hours 48, 49: open 148, close 149.5, high 151, low 147
    assert candles[["open", "high", "low", "close"]].values.tolist() == [
        [100.0, 200.0, 99.0, 123.5],
        [124.0, 149.0, 50.0, 147.5],
        [148.0, 151.0, 147.0, 149.5],
    ]


def test_four_hour_candles_start_at_00_04_08_12_16_20_utc():
    candles = kline.four_hourly(hours(10, start=utc(2025, 1, 1, 2)))  # 02:00 .. 11:00
    # 00-04 holds 02, 03 (i 0, 1); 04-08 holds i 2..5 (the spike is i 5); 08-12 holds i 6..9
    assert list(candles["time"]) == [DAY1, DAY1 + 4 * 3600, DAY1 + 8 * 3600]
    assert candles[["open", "high", "low", "close"]].values.tolist() == [
        [100.0, 103.0, 99.0, 101.5],
        [102.0, 200.0, 101.0, 105.5],
        [106.0, 111.0, 105.0, 109.5],
    ]
    assert all(t % (4 * 3600) == 0 for t in candles["time"])


def test_no_hourly_candles_give_no_candles():
    assert kline.daily(pd.DataFrame(columns=CANDLE_COLUMNS)).empty


# ---------------------------------------------------------------- marks (P-5: time, colour)


@pytest.mark.parametrize(
    ("kind", "outcome", "shape", "position", "colour"),
    [
        ("buy", "right", "arrowUp", "belowBar", SUCCESS),
        ("sell", "wrong", "arrowDown", "aboveBar", DANGER),
        ("buy", "not_due", "arrowUp", "belowBar", MUTED),
        ("journal_buy", "wrong", "circle", "belowBar", DANGER),
        ("journal_sell", "right", "circle", "aboveBar", SUCCESS),
        ("journal_none", "no_direction", "circle", "aboveBar", MUTED),
    ],
)
def test_a_mark_sits_on_the_start_of_its_candle_with_its_shape_and_its_outcomes_colour(kind, outcome, shape, position, colour):
    at = utc(2025, 1, 1, 5, 30)
    daily_mark = kline.mark_for(moment(at, kind, outcome), kline.DAY_HOURS)
    four_mark = kline.mark_for(moment(at, kind, outcome), kline.FOUR_HOURS)
    assert daily_mark.time == DAY1  # 05:30 lies in the day starting 00:00
    assert four_mark.time == DAY1 + 4 * 3600  # and in the 4-hour candle starting 04:00
    assert (daily_mark.shape, daily_mark.position, daily_mark.color) == (shape, position, colour)


# ---------------------------------------------------------------- which asset


def test_the_asset_named_among_the_moments_wins_otherwise_the_most_frequent():
    moments = [moment(T0, asset=a) for a in ("ETH", "BTC", "ETH", "SOL", "BTC", "ETH", "SOL")]
    assert kline.asset_counts(moments) == [("ETH", 3), ("BTC", 2), ("SOL", 2)]  # a tie goes by name
    assert kline.default_asset(["sol"], moments) == "SOL"
    assert kline.default_asset(["DOGE", "BTC"], moments) == "BTC"  # the first named asset that is there
    assert kline.default_asset(["DOGE"], moments) == "ETH"
    assert kline.default_asset([], moments) == "ETH"
    assert kline.default_asset(["BTC"], []) is None


# ---------------------------------------------------------------- the two windows


def test_the_overview_is_the_whole_book():
    assert kline.overview_window(utc(2024, 12, 25), utc(2026, 9, 23)) == (utc(2024, 12, 25), utc(2026, 9, 23))


def test_around_a_moment_is_30_days_each_side_cut_at_the_candles_edges():
    at = utc(2025, 6, 15, 12)
    assert kline.around_window(at, 30) == (utc(2025, 5, 16, 12), utc(2025, 7, 15, 12))
    assert kline.around_window(at, 7) == (utc(2025, 5, 16, 12), utc(2025, 7, 15, 12))  # a shorter light: still 30 after
    assert kline.around_window(at, 90) == (utc(2025, 5, 16, 12), utc(2025, 9, 13, 12))  # a longer light: its day is on the chart
    assert kline.around_window(at, 30, utc(2025, 6, 1), utc(2025, 6, 20)) == (utc(2025, 6, 1), utc(2025, 6, 20))


def test_around_draws_4_hour_candles_the_moments_mark_a_line_at_its_price_and_the_lights_day():
    hourly = hours(24 * 120, start=utc(2025, 1, 1))  # 2025-01-01 .. 2025-04-30
    at = utc(2025, 2, 10, 9, 45)
    chart = kline.around(hourly, moment(at, "sell", "wrong", price=2345.6, id_="t-7"), 30, "Sell · 2,345.6", "+30 d")
    # 4-hour candles from 01-11 08:00 (the one containing 09:45 minus 30 days) to 03-12 08:00
    assert chart.candles["time"].iloc[0] == kline.candle_start(utc(2025, 1, 11, 9, 45), 4) == to_ms(utc(2025, 1, 11, 8)) // 1000
    assert chart.candles["time"].iloc[-1] == to_ms(utc(2025, 3, 12, 8)) // 1000
    assert chart.price == 2345.6 and chart.focus == "t-7" and chart.mode == "around"
    own, day = chart.marks
    assert (own.time, own.text, own.shape, own.position, own.color) == (to_ms(utc(2025, 2, 10, 8)) // 1000, "Sell · 2,345.6", "arrowDown", "aboveBar", DANGER)
    assert (day.time, day.text) == (to_ms(utc(2025, 3, 12, 8)) // 1000, "+30 d")


def test_around_a_moment_near_the_edge_is_cut_and_a_day_past_the_candles_has_no_mark():
    hourly = hours(24 * 40, start=utc(2025, 1, 1))  # 2025-01-01 .. 2025-02-09 23:00
    chart = kline.around(hourly, moment(utc(2025, 1, 5, 1)), 30, "Buy", "+30 d")
    assert chart.candles["time"].iloc[0] == DAY1  # not 30 days back: the candles begin on 01-01
    assert chart.candles["time"].iloc[-1] == to_ms(utc(2025, 2, 4)) // 1000  # 30 days on: the candle holding 02-04 01:00
    assert [mark.text for mark in chart.marks] == ["Buy", "+30 d"]
    later = kline.around(hourly, moment(utc(2025, 1, 25, 1)), 30, "Buy", "+30 d")
    assert later.candles["time"].iloc[-1] == to_ms(utc(2025, 2, 9, 20)) // 1000  # cut at the last 4-hour candle there is
    assert [mark.text for mark in later.marks] == ["Buy"]  # 02-24 is past the candles: no mark for the light's day


# ---------------------------------------------------------------- the overview and the cap of 40


def test_the_overview_marks_the_newest_40_of_the_asset_and_says_how_many_there_were():
    hourly = hours(24 * 60, start=utc(2025, 1, 1))
    moments = [moment(utc(2025, 1, 1) + timedelta(days=d, hours=13), id_=f"b{d}") for d in range(45)]
    moments += [moment(utc(2025, 1, 3, 2), asset="ETH", id_="e1")]
    chart = kline.overview(hourly, moments, "BTC", utc(2025, 1, 1), utc(2025, 3, 1, 23))
    assert chart.total == 45 and len(chart.marks) == 40 and chart.capped
    assert [mark.id for mark in chart.marks] == [f"b{d}" for d in range(5, 45)]  # the five oldest dropped, oldest first
    assert all(mark.time == DAY1 + (d + 5) * 86400 for d, mark in enumerate(chart.marks))  # each on its day's start
    assert len(chart.candles) == 60 and chart.candles["time"].iloc[0] == DAY1  # daily candles 01-01 .. 03-01
    few = kline.overview(hourly, moments, "ETH", utc(2025, 1, 1), utc(2025, 3, 1))
    assert few.total == 1 and not few.capped and few.marks[0].time == DAY3


# ---------------------------------------------------------------- prices as the list and the marks write them


@pytest.mark.parametrize(
    ("value", "shown"),
    [(2345.6, "2,345.6"), (98581.98, "98,582.0"), (152.374, "152.37"), (1.0, "1.00"), (0.901371, "0.9014"), (0.0123456, "0.01235"), (None, "—")],
)
def test_price_text(value, shown):
    assert kline.price_text(value) == shown
