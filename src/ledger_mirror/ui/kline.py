"""Page 3's K-line chart, the arithmetic only (53B S-2): candles, marks, windows, which asset.
No Streamlit and no drawing here; ``components.kline_html`` turns the result into the chart.

- **Candles** come from the hourly cache (``prices.CandleStore``): a daily candle is a UTC
  calendar day, a 4-hour candle starts at 00, 04, 08, 12, 16 or 20 UTC. Open = the first
  hour's open, close = the last hour's close, high and low the extremes.
- **A mark** per similar moment sits on the candle containing it (its time is that candle's
  start): a buy is ▲ under the candle, a sell ▼ over it, a diary entry ● (under it when it
  leans to buying, over it otherwise). Its colour is how the moment turned out at the light's
  horizon: right green, wrong red, not due yet or without a direction grey.
- **Overview**: daily candles over the whole book (its first moment to today), every similar
  moment of one asset, the newest ``MAX_MARKS`` when there are more.
- **Around one moment**: 4-hour candles from 30 days before to 30 days after (further when the
  light looks further ahead, so its day is on the chart), cut where the candles end; the
  moment's own mark with its words, a line at its price, a small mark on the light's day.
- **Which asset**: the one the thought names when it is among the similar moments; otherwise
  the one with the most similar moments.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import pandas as pd

from ..prices import HOUR_MS, to_ms
from .data import Moment
from .theme import DANGER, MUTED, SUCCESS

DAY_HOURS = 24
FOUR_HOURS = 4
MAX_MARKS = 40  # more marks than this on one asset: only the newest are drawn
AROUND_DAYS = 30  # days shown before and after the chosen moment
CANDLE_FIELDS = ("time", "open", "high", "low", "close")
OUTCOME_COLOURS = {"right": SUCCESS, "wrong": DANGER}  # not due yet, no direction: MUTED


def aggregate(hourly: pd.DataFrame, hours: int) -> pd.DataFrame:
    """Candles of ``hours`` hours from hourly ones (``open_time_ms, open, high, low, close``), cut at UTC
    midnight and every ``hours`` after it. ``time`` is each candle's start in UTC seconds."""
    if hourly.empty:
        return pd.DataFrame(columns=list(CANDLE_FIELDS))
    frame = hourly.assign(open_time_ms=hourly["open_time_ms"].astype("int64")).sort_values("open_time_ms", kind="stable")
    span = hours * HOUR_MS
    frame = frame.assign(start=frame["open_time_ms"] - frame["open_time_ms"] % span)
    grouped = frame.groupby("start", sort=True).agg(open=("open", "first"), high=("high", "max"), low=("low", "min"), close=("close", "last"))
    grouped = grouped.reset_index()
    grouped["time"] = (grouped["start"] // 1000).astype("int64")
    return grouped[list(CANDLE_FIELDS)].reset_index(drop=True)


def daily(hourly: pd.DataFrame) -> pd.DataFrame:
    return aggregate(hourly, DAY_HOURS)


def four_hourly(hourly: pd.DataFrame) -> pd.DataFrame:
    return aggregate(hourly, FOUR_HOURS)


def candle_start(moment: datetime, hours: int) -> int:
    """The start (UTC seconds) of the ``hours``-hour candle containing ``moment``."""
    ms = to_ms(moment)
    return (ms - ms % (hours * HOUR_MS)) // 1000


# ---------------------------------------------------------------- marks


@dataclass
class Mark:
    time: int  # the start of the candle it sits on, UTC seconds
    shape: str  # arrowUp, arrowDown or circle (the chart library's names)
    position: str  # belowBar or aboveBar
    color: str
    id: str
    text: str = ""
    size: float = 1.0


def shape_of(kind: str) -> tuple[str, str]:
    """(shape, position) for a moment's kind: a buy ▲ under the candle, a sell ▼ over it, a diary entry ●."""
    if kind == "buy":
        return "arrowUp", "belowBar"
    if kind == "sell":
        return "arrowDown", "aboveBar"
    return "circle", "belowBar" if kind == "journal_buy" else "aboveBar"


def colour_of(outcome: str) -> str:
    return OUTCOME_COLOURS.get(outcome, MUTED)


def mark_for(moment: Moment, hours: int, text: str = "") -> Mark:
    shape, position = shape_of(moment.kind)
    return Mark(time=candle_start(moment.at, hours), shape=shape, position=position, color=colour_of(moment.outcome), id=moment.id, text=text)


# ---------------------------------------------------------------- which asset


def asset_counts(moments: list[Moment]) -> list[tuple[str, int]]:
    """Each asset among the moments with its count, the most first (a tie by name)."""
    counts: dict[str, int] = {}
    for moment in moments:
        counts[moment.asset] = counts.get(moment.asset, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def default_asset(named: list[str], moments: list[Moment]) -> str | None:
    """The asset the thought names, when it is among the moments (the first one named); otherwise the one
    with the most moments. None when there is no moment at all."""
    counts = asset_counts(moments)
    present = {asset for asset, _ in counts}
    for asset in named or []:
        if str(asset).upper() in present:
            return str(asset).upper()
    return counts[0][0] if counts else None


# ---------------------------------------------------------------- the two windows


def overview_window(first: datetime, now: datetime) -> tuple[datetime, datetime]:
    """The whole book: from its first moment to today."""
    return first, now


def around_window(moment: datetime, days: int, candles_from: datetime | None = None, candles_to: datetime | None = None) -> tuple[datetime, datetime]:
    """30 days before the moment to 30 days after it — or to the light's day when that is further —
    cut where the candles begin and end."""
    start = moment - timedelta(days=AROUND_DAYS)
    end = moment + timedelta(days=max(AROUND_DAYS, days))
    if candles_from is not None:
        start = max(start, candles_from)
    if candles_to is not None:
        end = min(end, candles_to)
    return start, end


def _between(candles: pd.DataFrame, start: datetime, end: datetime, hours: int) -> pd.DataFrame:
    lo, hi = candle_start(start, hours), candle_start(end, hours)
    return candles[(candles["time"] >= lo) & (candles["time"] <= hi)].reset_index(drop=True)


def _utc(seconds: int) -> datetime:
    return datetime.fromtimestamp(seconds, tz=timezone.utc)


# ---------------------------------------------------------------- what the chart draws


@dataclass
class ChartData:
    """Everything one chart needs, already computed: ``components.kline_html`` only draws it."""

    mode: str  # "overview" or "around"
    asset: str
    candles: pd.DataFrame  # time, open, high, low, close
    marks: list[Mark] = field(default_factory=list)
    total: int = 0  # this asset's moments before the cap
    price: float | None = None  # around one moment: the line's price
    focus: str | None = None  # around one moment: its id

    @property
    def capped(self) -> bool:
        return self.total > len(self.marks) and self.mode == "overview"


def overview(hourly: pd.DataFrame, moments: list[Moment], asset: str, first: datetime, now: datetime, cap: int = MAX_MARKS) -> ChartData:
    """Daily candles over the whole book and the asset's moments, the newest ``cap`` of them."""
    start, end = overview_window(first, now)
    candles = _between(daily(hourly), start, end, DAY_HOURS)
    mine = sorted((m for m in moments if m.asset == asset), key=lambda m: m.at, reverse=True)
    drawn = [mark_for(moment, DAY_HOURS) for moment in mine[:cap]]
    present = set(candles["time"])
    drawn = [mark for mark in drawn if mark.time in present]  # a moment outside the cached candles has nothing to sit on
    return ChartData(mode="overview", asset=asset, candles=candles, marks=sorted(drawn, key=lambda mark: mark.time), total=len(mine))


def around(hourly: pd.DataFrame, moment: Moment, days: int, label: str, day_label: str) -> ChartData:
    """4-hour candles around one moment; its own mark carries ``label``, the light's day ``day_label``."""
    candles = four_hourly(hourly)
    if candles.empty:
        return ChartData(mode="around", asset=moment.asset, candles=candles, price=moment.price, focus=moment.id, total=1)
    start, end = around_window(moment.at, days, _utc(int(candles["time"].iloc[0])), _utc(int(candles["time"].iloc[-1])) + timedelta(hours=FOUR_HOURS))
    candles = _between(candles, start, end, FOUR_HOURS)
    present = set(candles["time"])
    marks = []
    own = mark_for(moment, FOUR_HOURS, label)
    if own.time in present:
        marks.append(own)
    later = moment.at + timedelta(days=days)
    day_mark = Mark(time=candle_start(later, FOUR_HOURS), shape="circle", position="aboveBar", color=colour_of(moment.outcome),
                    id=f"{moment.id}+{days}", text=day_label, size=0.6)
    if day_mark.time in present:
        marks.append(day_mark)
    return ChartData(mode="around", asset=moment.asset, candles=candles, marks=marks, total=1, price=moment.price, focus=moment.id)


def price_text(value: float | None) -> str:
    """``2,345.6`` for a price of a thousand or more, ``152.37`` from one up, four significant digits below one;
    a dash when there is no price."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    size = abs(value)
    if size >= 1000:
        return f"{value:,.1f}"
    if size >= 1:
        return f"{value:,.2f}"
    if size == 0:
        return "0"
    digits = 3 - math.floor(math.log10(size))
    return f"{value:.{digits}f}"
