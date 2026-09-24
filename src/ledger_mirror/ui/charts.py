"""The two Altair charts, in the ledger's colours. Imported by the pages only.
Axis titles and tooltip titles come from the i18n table."""

from __future__ import annotations

from .data import quadrant_names  # 57B S-3: the four groups in plain words
import altair as alt
import pandas as pd

from ..i18n import DEFAULT_LANGUAGE, translator
from .theme import ACCENT, BORDER, BORDER_STRONG, MUTED, SURFACE

AXIS = dict(labelColor=MUTED, titleColor=MUTED, gridColor=BORDER, gridOpacity=0.6, domainColor=BORDER, tickColor=BORDER, labelFontSize=11, titleFontSize=11)


def _finish(chart: alt.Chart, height: int) -> alt.Chart:
    return (
        chart.properties(height=height, background=SURFACE, padding={"left": 12, "right": 16, "top": 8, "bottom": 4})
        .configure_view(strokeWidth=0)
        .configure_axis(**AXIS)
    )


def turnover_line(months: list[dict], language: str = DEFAULT_LANGUAGE) -> alt.Chart:
    """A2 month by month (Barber & Odean definition), an orange line."""
    t = translator(language)
    frame = pd.DataFrame(months) if months else pd.DataFrame(columns=["month", "turnover_barber_odean", "turnover_month_end", "unfinished"])
    frame = frame.dropna(subset=["turnover_barber_odean"]).copy()
    frame["when"] = pd.to_datetime(frame["month"] + "-01")
    base = alt.Chart(frame).encode(
        x=alt.X("when:T", axis=alt.Axis(format="%Y-%m", title=None, grid=False, labelAngle=0, tickCount={"interval": "month", "step": 3}, labelOverlap="greedy")),
        y=alt.Y("turnover_barber_odean:Q", axis=alt.Axis(title=t("chart.turnover.axis"), format=".2f")),
    )
    line = base.mark_line(color=ACCENT, strokeWidth=2, interpolate="monotone")
    points = base.mark_point(color=ACCENT, filled=True, size=36).encode(
        tooltip=[alt.Tooltip("month:N", title=t("chart.turnover.month")), alt.Tooltip("turnover_barber_odean:Q", title=t("chart.turnover.barber_odean"), format=".3f"),
                 alt.Tooltip("turnover_month_end:Q", title=t("chart.turnover.month_end"), format=".3f")]
    )
    return _finish(line + points, 230)


def quadrant_bars(frame: pd.DataFrame, language: str = DEFAULT_LANGUAGE) -> alt.Chart:
    """Page 2's chart: mean 30-day score per group of your mood (valence × arousal), the groups named in plain words
    (57B S-3), the count as ``117 trades``; fewer than three trades drawn hollow. The tooltip keeps valence · arousal."""
    t = translator(language)
    data = frame.copy()
    data["pct"] = (data["mean_score"] * 100).fillna(0.0)
    data["count"] = data["n"].map(lambda n: t("mirror.quadrants.count_one" if n == 1 else "chart.quadrants.count", n=n))
    data["group"] = quadrant_names(frame, language)
    order = list(data["group"])
    bars = (
        alt.Chart(data)
        .mark_bar(cornerRadiusEnd=6, strokeWidth=1.5, size=26)
        .encode(
            y=alt.Y("group:N", sort=order, axis=alt.Axis(title=None, labelLimit=260, labelPadding=8)),
            x=alt.X("pct:Q", axis=alt.Axis(title=t("chart.quadrants.axis"), format="+.0f", tickCount=6)),
            fill=alt.condition(alt.datum.hollow, alt.value("transparent"), alt.value(ACCENT)),
            stroke=alt.value(ACCENT),
            tooltip=[alt.Tooltip("group:N", title=t("mirror.quadrants.mood")), alt.Tooltip("label:N", title=t("chart.quadrants.quadrant")),
                     alt.Tooltip("n:Q", title=t("chart.quadrants.trades")), alt.Tooltip("pct:Q", title=t("chart.quadrants.axis"), format="+.1f")],
        )
    )
    # the count sits just past the end of its bar: to the right of a positive bar, to the left of a negative one
    text = alt.Chart(data).encode(y=alt.Y("group:N", sort=order), x=alt.X("pct:Q"), text="count:N")
    counts_right = text.transform_filter(alt.datum.pct >= 0).mark_text(align="left", dx=8, color=MUTED, fontSize=12)
    counts_left = text.transform_filter(alt.datum.pct < 0).mark_text(align="right", dx=-8, color=MUTED, fontSize=12)
    zero = alt.Chart(pd.DataFrame({"x": [0.0]})).mark_rule(color=BORDER_STRONG, strokeWidth=1).encode(x="x:Q")
    return _finish(bars + counts_right + counts_left + zero, 220)
