"""Pages 1 and 2 said plainly (57B): page 2's order, the table newest first 20 to a page, the mood chart's plain
groups, the crowd cards' shorter words; page 1's questions, plain readings and the ⓘ with the literature. The page
pieces are plain functions tested here; the pages themselves run with AppTest in a child process
(``tests/page_runs_57.py``), since this process must never import Streamlit."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest

from ledger_mirror.i18n import text

ROOT = Path(__file__).resolve().parents[1]


def run_pages(scenario: str):
    if find_spec("streamlit") is None:  # not importorskip: that would import Streamlit into this process
        pytest.skip("the [ui] extra is not installed")
    done = subprocess.run([sys.executable, "-m", "tests.page_runs_57", scenario], cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout.splitlines()[-1])


# ---------------------------------------------------------------- S-1: page 2's order


def test_page_two_puts_the_two_crowd_cards_side_by_side_between_the_chart_and_the_table():
    for page in run_pages("crowd_side_by_side"):
        t = lambda key: text(page["language"], key)  # noqa: E731
        assert not page["exception"], page
        assert page["titles"] == [t("mirror.quadrants.title"), t("crowd.buy.title"), t("crowd.sell.title"), t("mirror.table.title")]
        assert [[t("crowd.buy.title")], [t("crowd.sell.title")]] in page["rows"]  # one row of two columns, a card in each


# ---------------------------------------------------------------- S-2: the table, newest first, 20 to a page


@pytest.fixture
def demo(tmp_path, sample_backup, fake_store):
    from ledger_mirror.ui.data import load_demo
    from tests.conftest import SAMPLE, utc
    from tests.test_ui_data import write_fields

    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    return load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=utc(2026, 9, 19))


def golden_sections() -> dict[str, str]:
    from tests.test_english_golden import GOLDEN, sections

    return sections(GOLDEN.read_text(encoding="utf-8"))


def rendered_sections(demo, language: str = "en") -> dict[str, str]:
    from tests.test_english_golden import render_pages

    return {name: body + "\n" for name, body in render_pages(demo, language)}  # as the golden file writes a section


ROW = re.compile(r"<tr>.*?</tr>")
DATE = re.compile(r'<td class="lm-date">([^<]*)</td>')


def test_the_rows_are_newest_first_by_moment_and_by_id_at_the_same_moment():
    from datetime import datetime, timezone

    import pandas as pd

    from ledger_mirror.mirror import mirror_table
    from ledger_mirror.schema import NoteFields
    from ledger_mirror.ui.data import mirror_rows

    at = lambda day, hour: datetime(2026, 1, day, hour, tzinfo=timezone.utc)  # noqa: E731
    moments = {"b": at(2, 9), "a": at(2, 9), "c": at(1, 23), "d": at(3, 1), "e": at(2, 9)}  # three trades at the same moment
    scored = pd.DataFrame([
        {"trade_id": key, "occurred_at": f"{when:%Y-%m-%dT%H:%M:%S}+00:00", "asset_symbol": "BTC", "type": "buy", "has_words": True, "non_decision": False,
         "score_7d": 0.01, "score_30d": 0.02, "score_90d": 0.03}
        for key, when in moments.items()
    ])
    table = mirror_table(scored, {key: NoteFields.model_validate({"valence": "positive"}) for key in moments}, {})
    rows = mirror_rows(table, {key: {"text": key, "source": "at_the_time"} for key in moments}, moments=moments)
    assert list(rows["trade_id"]) == ["d", "a", "b", "e", "c"]
    assert list(mirror_rows(table.iloc[::-1].reset_index(drop=True), None, moments=moments)["trade_id"]) == ["d", "a", "b", "e", "c"]  # whatever order the table is in
    # without moments, the table's own order (the moments' order, as trades_frame sorts it) read backwards
    assert list(mirror_rows(table, None)["trade_id"]) == ["e", "d", "c", "a", "b"]


def test_a_page_holds_twenty_rows_and_the_last_one_the_rest(demo):
    import pandas as pd

    from ledger_mirror.ui.data import TABLE_PAGE_SIZE, mirror_rows, table_page, trade_moments

    rows = mirror_rows(demo.table, demo.notes, moments=trade_moments(demo.trades))
    assert TABLE_PAGE_SIZE == 20 and len(rows) == 43
    pieces = [table_page(rows, page) for page in (1, 2, 3)]
    assert [(len(shown), page, pages) for shown, page, pages in pieces] == [(20, 1, 3), (20, 2, 3), (3, 3, 3)]
    assert pd.concat([shown for shown, _, _ in pieces]).equals(rows)  # the pages together are the table, each row once
    assert table_page(rows, 0)[1:] == (1, 3) and table_page(rows, 99)[1:] == (3, 3)  # a page out of range is brought back within
    empty = rows.iloc[0:0]
    assert table_page(empty, 5)[1:] == (1, 1) and table_page(empty, 5)[0].empty
    # the first row is the newest trade with words in the whole book
    newest = demo.trades[demo.trades["trade_id"].astype(str).isin(set(rows["trade_id"]))].sort_values("moment_utc").iloc[-1]
    assert rows.iloc[0]["trade_id"] == str(newest["trade_id"]) and rows.iloc[0]["date"] == str(newest["occurred_at"])[:10]


@pytest.mark.parametrize("name", ["mirror.table", "mirror.table.all_fields"])
def test_the_table_sections_hold_the_golden_rows_newest_first(demo, name):
    """What ``mirror.table`` and ``mirror.table.all_fields`` mean since 57B took them out of the golden comparison:
    the same head, the very same rows, now newest first; the table section ends with the pager's words."""
    then, now = golden_sections()[name], rendered_sections(demo)[name]
    old, new = ROW.findall(then), ROW.findall(now)
    assert new[0] == old[0] and len(new) == len(old) == 44  # the head row, then the 43 trades with words
    assert new[1:] == old[:0:-1]  # the golden rows read backwards: the sample's moments are distinct and go with its dates
    dates = DATE.findall(now)
    assert dates == sorted(dates, reverse=True) and dates[0] == "2026-09-10"
    if name == "mirror.table":
        assert now.endswith("\n".join(["", text("en", "mirror.pager.prev"), '<p class="lm-pager-where">Page 1 of 3</p>', "Next ›", "Go to page", "Page 3", ""]))


def test_the_table_head_says_newest_first_twenty_to_a_page(demo):
    then, now = golden_sections()["mirror.table_head"], rendered_sections(demo)["mirror.table_head"]
    assert "oldest first" in then and "oldest first" not in now
    assert "newest first, 20 to a page." in now and now.replace("newest first, 20 to a page.", "oldest first.") == then
    zh = rendered_sections(demo, "zh-CN")["mirror.table_head"]
    assert "最新的在前，每页 20 笔。" in zh and "最早" not in zh


def test_the_pager_keeps_its_page_through_the_switches():
    """The page on screen survives the eight-field switch and the language switch; a page is picked in the box too.
    No Previous on the first page, no Next on the last; 20 rows a page, the last page the rest."""
    steps = {step["step"]: step for step in run_pages("pager")}
    newest = steps["start"]["newest"]
    first = steps["start"]
    assert (first["page"], first["rows"], first["prev"], first["next"], first["pick"]) == (1, 20, False, True, 1)
    assert first["first"] == newest and first["where"] == "第 1 页，共 3 页" and first["pick_label"] == "跳到第几页"
    assert steps["next"]["page"] == 2 and steps["next"]["rows"] == 20 and steps["next"]["prev"] and steps["next"]["next"]
    assert steps["next"]["dates"][0] <= first["dates"][-1]  # page 2 goes on where page 1 stopped
    for name in ("eight_fields", "english", "back_to_chinese"):
        assert steps[name]["page"] == 2 and steps[name]["dates"] == steps["next"]["dates"], name
    assert steps["eight_fields"]["heads"] == steps["next"]["heads"] + 4  # the switch took, the page stayed
    assert steps["english"]["where"] == "Page 2 of 3" and steps["english"]["prev_label"] == "‹ Previous"
    last = steps["picked_last"]
    assert (last["page"], last["rows"], last["prev"], last["next"], last["pick"]) == (3, 3, True, False, 3)
    assert steps["previous"]["page"] == 2 and steps["previous"]["dates"] == steps["next"]["dates"]
    assert all(not step["exception"] for step in steps.values())
    every = first["dates"] + steps["next"]["dates"] + last["dates"]
    assert len(every) == 43 and every == sorted(every, reverse=True)


# ---------------------------------------------------------------- S-3: your mood when you wrote, and the result 30 days later


GROUPS = {
    "en": ["Upbeat and calm", "Upbeat and excited", "Upset and calm", "Upset and agitated"],
    "zh-CN": ["开心而平静", "开心又激动", "难受而平静", "难受又激动"],
}


@pytest.mark.parametrize("language", ["en", "zh-CN"])
def test_the_mood_chart_names_its_four_groups_plainly_and_counts_in_trades(demo, language):
    from ledger_mirror.ui import charts
    from ledger_mirror.ui.data import quadrant_frame, quadrant_names

    frame = quadrant_frame(demo.table, language=language)
    assert quadrant_names(frame, language) == GROUPS[language]
    assert rendered_sections(demo, language)["mirror.quadrant_labels"] == "\n".join(GROUPS[language]) + "\n"
    spec = charts.quadrant_bars(frame, language).to_dict()
    rows = next(iter(spec["datasets"].values()))
    one, many = ("1 trade", "{} trades") if language == "en" else ("1 笔", "{} 笔")
    assert [row["group"] for row in rows] == GROUPS[language]
    assert [row["count"] for row in rows] == [one if row["n"] == 1 else many.format(row["n"]) for row in rows]
    assert [row["n"] for row in rows] == [0, 3, 1, 0] and "n = " not in json.dumps(spec, ensure_ascii=False)
    assert [row["label"] for row in rows] == list(frame["label"])  # valence · arousal stays in the tooltip
    bars = spec["layer"][0]["encoding"]
    assert bars["y"]["field"] == "group" and [tip["field"] for tip in bars["tooltip"]] == ["group", "label", "n", "pct"]


def test_the_chart_section_now_names_the_mood_in_its_tooltip(demo):
    then, now = golden_sections()["chart.quadrants"], rendered_sections(demo)["chart.quadrants"]
    assert set(now.split("\n")) - set(then.split("\n")) == {"mood"} and set(then.split("\n")) <= set(now.split("\n"))
    assert "心情" in rendered_sections(demo, "zh-CN")["chart.quadrants"].split("\n")


@pytest.mark.parametrize("language", ["en", "zh-CN"])
def test_the_mood_chart_head_says_what_a_score_is_and_hides_the_literature_in_the_info(demo, language):
    now = rendered_sections(demo, language)["mirror.quadrants_head"]
    t = lambda key, **values: text(language, key, **values)  # noqa: E731
    assert now.startswith(f'<p class="lm-card-title">{t("mirror.quadrants.title")}</p><span class="lm-info lm-info-right" tabindex="0"')
    assert now.endswith(f'<p class="lm-card-sub">{t("mirror.quadrants.sub", excluded=39)}</p>\n')  # 43 trades with words, 4 in the groups
    assert f'<span class="lm-info-box" role="tooltip"><span class="lm-info-row">{t("mirror.quadrants.info")}</span></span>' in now
    assert "valence" in t("mirror.quadrants.info") and "arousal" in t("mirror.quadrants.info")
    sub = t("mirror.quadrants.sub", excluded=39)
    for words in {"en": ("30 days later", "counted positive when you were right", "fewer than 3 trades is drawn hollow", "Not drawn: 39"),
                  "zh-CN": ("30 天后的平均成绩", "做对了记正", "不到 3 笔的组画成空心条", "没画进来的：39 笔")}[language]:
        assert words in sub, words
    assert "n = " not in now and "N = " not in now
    then = golden_sections()["mirror.quadrants_head"]
    assert then.startswith('<p class="lm-card-title">How you felt vs what happened</p>')  # what it replaced


def test_the_statisticians_n_is_no_longer_the_same_in_every_language():
    """05A D-6 kept ``n = 3`` in both languages; 57B 〇-9 writes ``3 trades`` / ``3 笔`` and takes only that key off the list."""
    from ledger_mirror.i18n import SAME_IN_EVERY_LANGUAGE

    assert set(SAME_IN_EVERY_LANGUAGE) == {"sidebar.title", "app.title"}
    assert text("en", "chart.quadrants.count", n=117) == "117 trades" and text("zh-CN", "chart.quadrants.count", n=117) == "117 笔"


# ---------------------------------------------------------------- S-4: the crowd's two cards, said shorter


@pytest.fixture
def crowd_demo(tmp_path, sample_backup, fake_store):
    from ledger_mirror.ui.data import load_demo
    from tests.conftest import SAMPLE
    from tests.test_crowd_data import write_made_up_cache
    from tests.test_journal import JOURNAL, JOURNAL_FIELDS
    from tests.test_no_journal_golden import FIXED_NOW
    from tests.test_ui_data import write_fields

    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    write_made_up_cache(tmp_path, FIXED_NOW.date())
    return load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=FIXED_NOW, journal=JOURNAL, journal_fields=JOURNAL_FIELDS)


# the Chinese subtitles 54B wrote, for the length comparison
SUBS_54 = {
    "buy": "你的每一笔买入，按那天（UTC）的人群情绪分档；指数来自 alternative.me 的加密货币恐惧贪婪指数，缓存到 {last}。看 {days} 天成绩，对 = 大于零。只报数，不下结论、不亮灯。",
    "sell": "你的每一笔卖出，按那天（UTC）的人群情绪分档；指数来自 alternative.me 的加密货币恐惧贪婪指数，缓存到 {last}。看 {days} 天成绩，对 = 大于零。只报数，不下结论、不亮灯。",
}


@pytest.mark.parametrize("kind", ["buy", "sell"])
@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_the_crowd_cards_say_it_shorter_and_keep_the_source_behind_the_info(crowd_demo, kind, language):
    from ledger_mirror.ui import components
    from ledger_mirror.ui.data import crowd_rows

    t = lambda key, **values: text(language, key, **values)  # noqa: E731
    card = components.crowd_card(crowd_rows(crowd_demo.table, crowd_demo.crowd_trades, kind), kind, crowd_demo.crowd.last, 30, language)
    title, sub = t(f"crowd.{kind}.title"), t(f"crowd.{kind}.sub", days=30)
    assert card.startswith(f'<div class="lm-card"><p class="lm-card-title">{title}</p><span class="lm-info lm-info-right" tabindex="0"')
    info = re.search(r'<span class="lm-info-box" role="tooltip">(.*?)</span></span>', card).group(1)
    assert "alternative.me" in info and "2026-09-19" in info and "UTC" in info
    assert f'<p class="lm-card-sub">{sub.replace("&", "&amp;")}</p>' in card
    assert "alternative.me" not in sub and "2026" not in sub and "{last}" not in raw_value(language, f"crowd.{kind}.sub")
    if language == "zh-CN":
        assert len(sub) < len(SUBS_54[kind].format(last="2026-09-19", days=30)) and "看 30 天成绩" in sub
    # the table is the one 54B drew: every level, the usual, the days without an index
    table = card[card.index('<table class="lm-table lm-crowd-table">'):]
    assert table.count("<tr") == 8 and t("crowd.row.usual") in table and t("crowd.row.missing") in table


def raw_value(language: str, key: str) -> str:
    from ledger_mirror.i18n import TABLES

    return TABLES[language][key]
