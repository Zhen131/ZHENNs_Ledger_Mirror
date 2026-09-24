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


# ---------------------------------------------------------------- page 2: the crowd × your trades (S-4, P-2)


@pytest.fixture
def demo(tmp_path, sample_backup, fake_store):
    from ledger_mirror.ui.data import load_demo
    from tests.conftest import SAMPLE
    from tests.test_crowd_data import write_made_up_cache
    from tests.test_journal import JOURNAL, JOURNAL_FIELDS
    from tests.test_ui_data import write_fields

    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    write_made_up_cache(tmp_path, FIXED_NOW.date())
    return load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=FIXED_NOW, journal=JOURNAL, journal_fields=JOURNAL_FIELDS)


@pytest.mark.parametrize("kind", ["buy", "sell"])
def test_p2_the_five_levels_and_the_missing_add_up_to_all_your_trades_of_that_kind(demo, kind):
    from ledger_mirror.ui.data import crowd_rows

    rows = {row["row"]: row for row in crowd_rows(demo.table, demo.crowd_trades, kind)}
    assert list(rows) == ["extreme_fear", "fear", "neutral", "greed", "extreme_greed", "usual", "missing"]
    mine = demo.table[demo.table["type"] == kind]
    assert rows["usual"]["n"] == len(mine) > 0
    assert sum(rows[level]["n"] for level in crowd.LEVELS) + rows["missing"]["n"] == rows["usual"]["n"]
    assert sum(rows[level]["due"] for level in crowd.LEVELS) + rows["missing"]["due"] == rows["usual"]["due"]
    # the same counts worked out another way: each trade's UTC date through the made-up cache's formula
    moments = demo.lookup.trades_at()
    expected: dict[str, list[float]] = {}
    for trade in mine.itertuples():
        day = moments[str(trade.trade_id)].tz_convert("UTC").date()
        level = "missing" if day == GAP else crowd.PROVIDER_NAMES[NAMES[day.toordinal() % 5]]
        expected.setdefault(level, []).append(trade.score_30d)
    for level in (*crowd.LEVELS, "missing"):
        scores = [s for s in expected.get(level, []) if s == s]  # NaN: not due
        assert rows[level]["n"] == len(expected.get(level, [])) and rows[level]["due"] == len(scores), level
        assert rows[level]["right"] == sum(1 for s in scores if s > 0)
        assert rows[level]["mean"] == (pytest.approx(sum(scores) / len(scores)) if scores else None)
    assert rows["missing"]["n"] == sum(1 for t in mine.itertuples() if moments[str(t.trade_id)].date() == GAP)


def test_the_card_reports_counts_only_in_both_languages(demo):
    from ledger_mirror.agents.summarizer import violates
    from ledger_mirror.ui.data import crowd_rows

    rows = crowd_rows(demo.table, demo.crowd_trades, "buy")
    zh = components.crowd_card(rows, "buy", demo.crowd.last, 30, "zh-CN")
    en = components.crowd_card(rows, "buy", demo.crowd.last, 30, "en")
    assert zh.startswith('<div class="lm-card"><p class="lm-card-title">人群情绪 × 你的买入</p>')
    assert "缓存到 2026-09-19" in zh and "看 30 天成绩" in zh and "只报数，不下结论、不亮灯。" in zh
    assert "<th>那天人群</th>" in zh and "30 天到期" in zh and "你平时（全部）" in zh and "缺指数" in zh
    assert en.startswith('<div class="lm-card"><p class="lm-card-title">Crowd mood × your buys</p>') and "No index that day" in en
    for level in crowd.LEVELS:
        assert f'<span class="lm-crowd-dot lm-crowd-{level}"></span>{text("zh-CN", f"crowd.level.{level}")}</td>' in zh
    for card in (zh, en):
        assert "lm-light" not in card  # no light, no verdict words
        for level in ("worse", "better", "no_difference", "too_few"):
            assert text("en", f"verdict.level.{level}") not in card and text("zh-CN", f"verdict.level.{level}") not in card
    assert violates(re_text(zh)) == [] and violates(re_text(en)) == []  # the card's sub says "no verdict", never advice


def re_text(html: str) -> str:
    """The words a card shows: tags dropped, entities (``&#x27;``) turned back into characters."""
    import re
    from html import unescape

    return unescape(re.sub(r"<[^>]+>", " ", html))


def test_the_cards_numbers_are_the_same_in_both_languages(demo):
    import re
    from collections import Counter

    from ledger_mirror.ui.data import crowd_rows

    for kind in ("buy", "sell"):
        rows = crowd_rows(demo.table, demo.crowd_trades, kind)
        number = re.compile(r"[+-]?\d+(?:\.\d+)?%?")
        zh = re_text(components.crowd_card(rows, kind, demo.crowd.last, 30, "zh-CN"))
        en = re_text(components.crowd_card(rows, kind, demo.crowd.last, 30, "en"))
        assert Counter(number.findall(zh)) == Counter(number.findall(en))


def test_page_two_with_a_cache_has_the_two_cards_after_the_quadrants_and_before_the_table():
    """54B put the two cards last; 57B S-1 moved the table below them. The whole order, not only the last two titles."""
    pages = run_page("crowd_page_two")
    for page in pages:
        assert not page["exception"], page
        t = lambda key: text(page["language"], key)  # noqa: E731
        assert page["titles"] == [t("mirror.quadrants.title"), t("crowd.buy.title"), t("crowd.sell.title"), t("mirror.table.title")]


# ---------------------------------------------------------------- the words (S-5): both tables, no English in the Chinese pieces


def test_every_crowd_piece_in_chinese_leaks_no_english_and_carries_the_same_numbers(demo, monkeypatch):
    import re
    from collections import Counter

    from ledger_mirror import i18n
    from ledger_mirror.i18n import EN, SAME_IN_EVERY_LANGUAGE
    from ledger_mirror.ui.data import Moment, crowd_rows

    monkeypatch.setattr(i18n, "MISSING", set())
    moments = [Moment(key, at, "BTC", "buy", 1.0, "x", None, "not_due") for key, at in list(demo.lookup.trades_at().items())[:12]]

    def pieces(language: str) -> str:
        parts = [components.crowd_tag(demo.crowd.latest(), FIXED_NOW.date(), language), components.crowd_tag(demo.crowd.latest(), date(2026, 9, 30), language)]
        parts += [components.crowd_that_day(demo.crowd.on(m.at), language) for m in moments]
        parts.append(components.with_crowd(components.moment_rows(moments, language), moments, demo.crowd, language).to_csv(index=False))
        parts += [components.crowd_card(crowd_rows(demo.table, demo.crowd_trades, kind), kind, demo.crowd.last, 30, language) for kind in ("buy", "sell")]
        return re_text("\n".join(parts))

    english, chinese = pieces("en"), pieces("zh-CN")
    number = re.compile(r"[+-]?\d[\d,]*(?:\.\d+)?%?")
    assert Counter(number.findall(english)) == Counter(number.findall(chinese))
    leaks = [(key, part) for key, sentence in EN.items() if key not in SAME_IN_EVERY_LANGUAGE
             for part in re.split(r"\{[^}]*\}", sentence) if len(part) >= 6 and part in chinese]
    assert not leaks, leaks
    assert i18n.MISSING == set() and "人群" in chinese and "那天没有指数" in chinese
