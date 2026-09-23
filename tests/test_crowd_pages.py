"""The crowd's mood on the pages (54B S-3, S-4): page 3's tag by the main light, the list's column, the
line under the chart around a moment; page 2's two cards. Page pieces are plain functions tested here;
the pages themselves run with AppTest in a child process (``tests/page_runs.py``). The made-up cache of
``tests/test_crowd_data.py``: every number below follows from its two formulas."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from ledger_mirror import crowd
from ledger_mirror.i18n import text
from ledger_mirror.ui import components
from tests.test_crowd_data import GAP, NAMES, made_up_value
from tests.test_look_state import run_page
from tests.test_no_journal_golden import FIXED_NOW


def made_up(day: date, language: str) -> str:
    """How the list writes the made-up cache's mood of ``day``."""
    if day == GAP:
        return text(language, "crowd.none")
    return f"{text(language, f'crowd.level.{crowd.PROVIDER_NAMES[NAMES[day.toordinal() % 5]]}')} {made_up_value(day)}"


# ---------------------------------------------------------------- the pieces


@pytest.mark.parametrize(("language", "today", "stale", "that_day", "none"), [
    ("zh-CN", "今天人群：贪婪 71", "9-22 人群：贪婪 71", "那天人群：极度贪婪 78", "那天人群：那天没有指数"),
    ("en", "Crowd today: Greed 71", "Crowd on 9-22: Greed 71", "Crowd that day: Extreme Greed 78", "Crowd that day: no index that day"),
])
def test_the_tag_and_the_line_under_the_chart(language, today, stale, that_day, none):
    mood = crowd.Mood(date(2026, 9, 22), 71, "greed")
    assert components.crowd_tag(mood, date(2026, 9, 22), language).endswith(f'<span class="lm-crowd-dot lm-crowd-greed"></span>{today}</div>')
    assert components.crowd_tag(mood, date(2026, 9, 24), language).endswith(f"{stale}</div>")  # the cache stops earlier: dated
    assert components.crowd_that_day(crowd.Mood(date(2026, 9, 22), 78, "extreme_greed"), language) == f'<p class="lm-kline-note">{that_day}</p>'
    assert components.crowd_that_day(None, language) == f'<p class="lm-kline-note">{none}</p>'


def test_the_five_levels_have_both_languages_and_the_providers_english():
    assert [text("en", f"crowd.level.{level}") for level in crowd.LEVELS] == list(crowd.PROVIDER_NAMES)
    assert [text("zh-CN", f"crowd.level.{level}") for level in crowd.LEVELS] == ["极度恐惧", "恐惧", "中性", "贪婪", "极度贪婪"]


def test_the_lists_new_column_goes_before_the_words():
    from ledger_mirror.ui.data import Moment

    index = crowd.CrowdIndex(crowd.parse({"data": [{"value": "78", "value_classification": "Extreme Greed", "timestamp": "1790035200"}]}))
    moments = [Moment("a", datetime(2026, 9, 22, 23, tzinfo=timezone.utc), "BTC", "buy", 1.0, "x", None, "not_due"),
               Moment("b", datetime(2026, 9, 21, 23, tzinfo=timezone.utc), "BTC", "buy", 1.0, "y", None, "not_due")]
    rows = components.with_crowd(components.moment_rows(moments, "zh-CN"), moments, index, "zh-CN")
    assert list(rows.columns) == ["date", "asset", "kind", "price", "score", "outcome", "crowd", "words"]
    assert list(rows["crowd"]) == ["极度贪婪 78", "那天没有指数"]
    assert list(components.moment_rows(moments, "zh-CN").columns) == list(components.MOMENT_COLUMNS)  # the old rows are untouched


# ---------------------------------------------------------------- page 3 with a cache (AppTest)


@pytest.mark.parametrize(("scenario", "tag_zh", "tag_en"), [
    ("crowd_today", "今天人群：", "Crowd today: "),
    ("crowd_earlier", "9-1 人群：", "Crowd on 9-1: "),
])
def test_page_three_shows_the_tag_the_column_and_the_line(scenario, tag_zh, tag_en):
    last = FIXED_NOW.date() if scenario == "crowd_today" else FIXED_NOW.date().replace(day=1)
    pages = run_page(scenario)
    assert [page["calls"] for page in pages] == [6, 12]  # the scripted model, one look per language; never the real one
    for page in pages:
        language = page["language"]
        assert not page["exception"] and page["beside"], page  # the tag shares a row with the main light
        label = (tag_zh if language == "zh-CN" else tag_en) + made_up(last, language)
        assert len(page["tags"]) == 1 and page["tags"][0].endswith(f"{label}</div>")
        for name in ("trades", "journal"):
            assert page["columns"][name][-2:] == ["crowd", "words"]
        # the three similar trades, newest first: 2025-02-03 (ETH), 2025-01-20 (SOL), 2025-01-12 (BTC, the day the cache lacks)
        assert page["crowd"]["trades"] == [made_up(date(2025, 2, 3), language), made_up(date(2025, 1, 20), language), made_up(GAP, language)]
        assert page["crowd"]["journal"] == [made_up(date(2025, 1, 20), language)]  # j-0001: 21:15 in UTC+8 is 13:15 UTC on the 20th
        line = f"{text(language, 'crowd.that_day', mood=made_up(date(2025, 2, 3), language))}"
        assert f'<p class="lm-kline-note">{line}</p>' in page["that_day"]  # around the first trade
