"""The K-line chart's HTML (53B S-3, P-3): one self-contained document — the library's text, the data,
the few lines that draw it. Nothing to fetch, the TradingView logo left on, the theme's colours with
paler candles. No Streamlit, no browser (the browser check is S-7's)."""

from __future__ import annotations

import json
import re

import pytest

from ledger_mirror.ui import components, kline
from ledger_mirror.ui.chartlib import library_js
from ledger_mirror.ui.theme import ACCENT_STRONG, DANGER, MUTED, SHELL, SUCCESS
from tests.conftest import utc
from tests.test_kline import hours, moment

FETCHING = re.compile(r"<script\b[^>]*\bsrc\s*=|<link\b|@import|url\(\s*['\"]?(?:https?:)?//", re.I)  # a CSS url() of a page, not #a


def data_of(html: str) -> dict:
    found = re.search(r'<script type="application/json" id="kline-data">(.*?)</script>', html, re.S)
    return json.loads(found.group(1))


@pytest.fixture
def overview():
    moments = [moment(utc(2025, 1, 3, 5), "buy", "right", id_="a"), moment(utc(2025, 1, 9, 22), "sell", "wrong", id_="b"),
               moment(utc(2025, 1, 12, 1), "journal_none", "no_direction", id_="c")]
    return kline.overview(hours(24 * 20, start=utc(2025, 1, 1)), moments, "BTC", utc(2025, 1, 1), utc(2025, 1, 20, 23))


@pytest.fixture
def around():
    chosen = moment(utc(2025, 1, 9, 22), "sell", "wrong", price=2345.6, id_="b")
    return kline.around(hours(24 * 60, start=utc(2025, 1, 1)), chosen, 30, components.moment_label("sell", 2345.6, "zh-CN"), "+30 天")


def test_the_chart_fetches_nothing_and_carries_the_library_itself(overview, around):
    for chart in (overview, around):
        for language in ("en", "zh-CN"):
            html = components.kline_html(chart, language)
            assert not FETCHING.search(html)  # no <script src>, no <link href>, no CSS import or url()
            assert not re.search(r"(?:src|href)\s*=\s*[\"']?https?://", html, re.I)
            assert html.count("TradingView Lightweight Charts™ v5.2.1") == 1 and html.count("<script") == 3
            assert "createSeriesMarkers(series, spec.marks)" in html and ">UTC</div>" in html


def test_the_logo_stays_on(overview):
    html = components.kline_html(overview)
    assert "attributionLogo: true" in html and not re.search(r"attributionLogo\s*:\s*(false|!1)", html)
    assert "attributionLogo:!0" in library_js()


def test_the_data_is_the_computed_chart(overview, around):
    data = data_of(components.kline_html(overview))
    assert len(data["candles"]) == 20 and data["candles"][0] == {"time": 1735689600, "open": 100.0, "high": 200.0, "low": 99.0, "close": 123.5}
    assert [(m["id"], m["shape"], m["position"], m["color"]) for m in data["marks"]] == [
        ("a", "arrowUp", "belowBar", SUCCESS), ("b", "arrowDown", "aboveBar", DANGER), ("c", "circle", "aboveBar", MUTED)]
    assert data["priceLine"] is None and data["intraday"] is False and data["locale"] == "en-US"
    near = data_of(components.kline_html(around, "zh-CN"))
    assert near["priceLine"] == {"price": 2345.6, "color": ACCENT_STRONG} and near["intraday"] is True and near["locale"] == "zh-CN"
    assert [m["text"] for m in near["marks"]] == ["卖出 · 2,345.6", "+30 天"]


def test_the_colours_are_the_themes_and_the_candles_a_shade_paler(overview):
    colours = data_of(components.kline_html(overview))["colors"]
    assert colours["background"] == SHELL and colours["text"] == MUTED
    assert colours["up"] == "rgba(63, 116, 84, 0.42)" and colours["down"] == "rgba(165, 65, 53, 0.42)"  # SUCCESS and DANGER, paler
    assert SUCCESS == "#3f7454" and DANGER == "#a54135"


def test_nothing_in_the_data_can_close_the_script(overview):
    overview.marks[0].id = "</script><script>alert(1)</script>"
    html = components.kline_html(overview)
    assert "</script><script>alert(1)" not in html and data_of(html)["marks"][0]["id"] == "</script><script>alert(1)</script>"


@pytest.mark.parametrize(
    ("kind", "price", "language", "label"),
    [("buy", 2345.6, "en", "Buy · 2,345.6"), ("buy", 2345.6, "zh-CN", "买入 · 2,345.6"), ("sell", 0.90137, "zh-CN", "卖出 · 0.9014"),
     ("journal_buy", 98000.0, "zh-CN", "日记 · 偏买"), ("journal_sell", None, "en", "Diary · leaning sell"), ("journal_none", 1.0, "zh-CN", "日记 · 没方向")],
)
def test_the_chosen_moments_label(kind, price, language, label):
    assert components.moment_label(kind, price, language) == label


def test_the_lines_under_the_chart():
    assert components.kline_note("kline.caption", "zh-CN") == '<p class="lm-kline-note">这是过去的你，不是未来的 K 线。</p>'
    assert components.kline_note("kline.caption", "en") == '<p class="lm-kline-note">This is your past, not the future chart.</p>'
    assert components.kline_note("kline.capped", "zh-CN", total=62, shown=40) == '<p class="lm-kline-note">共 62 个，只标了最近 40 个。</p>'
    assert components.kline_note("kline.no_candles", "en", asset="<b>") == '<p class="lm-kline-note">No cached candles for &lt;b&gt;, so there is no chart for it.</p>'
