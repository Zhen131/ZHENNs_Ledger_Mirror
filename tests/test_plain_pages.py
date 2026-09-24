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
    assert now.startswith(f'<p class="lm-card-title">{t("mirror.quadrants.title")}</p><span class="lm-info lm-info-title" tabindex="0"')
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
    assert card.startswith(f'<div class="lm-card"><p class="lm-card-title">{title}</p><span class="lm-info lm-info-title" tabindex="0"')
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


# ---------------------------------------------------------------- S-5: page 1, questions for titles, the literature behind the ⓘ


QUESTIONS = {
    "zh-CN": ["赚了就跑、亏了死扛？", "一个月里买卖得有多勤？", "大涨之后才去买？", "亏了以后，下一笔买得更大？", "卖的时候，专挑最赚或最亏的那个？", "卖掉以后，又买回来了？"],
    "en": ["Sell winners, hold losers?", "How much do you trade in a month?", "Buying right after a big jump?", "Bigger buys after a loss?",
           "Selling only your best or worst position?", "Buying back what you sold?"],
}
ACADEMIC = {"zh-CN": ("学术名：", ["处置效应", "月换手率", "追高", "亏了之后加码", "排名效应", "回购效应"]),
            "en": ("In the literature: ", ["disposition effect", "monthly turnover", "chasing", "adding after a loss", "rank effect", "repurchase after a sale"])}
CARD_START = '<div class="lm-card lm-metric lm-indicator">'


@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_the_six_cards_ask_a_question_name_the_literature_in_small_print_and_keep_it_behind_the_info(demo, language):
    from ledger_mirror.ui.data import checkup_cards

    t = lambda key, **values: text(language, key, **values)  # noqa: E731
    cards = checkup_cards(demo.indicators, language)
    grid = rendered_sections(demo, language)["checkup.indicator_grid"]
    pieces = grid.split(CARD_START)[1:]
    assert len(pieces) == 6 and [c["question"] for c in cards] == QUESTIONS[language]
    prefix, names = ACADEMIC[language]
    for card, piece, name in zip(cards, pieces, names):
        esc = lambda value: value.replace("&", "&amp;")  # noqa: E731
        assert piece.startswith('<span class="lm-info lm-info-corner" tabindex="0"')  # the ⓘ first, floated to the top-right corner
        info, body = piece.split("</span></span></span>", 1)
        assert body.startswith(f'<div class="lm-eyebrow">{card["key"]}</div><div class="lm-indicator-question">{card["question"]}</div>'
                               f'<div class="lm-indicator-academic">{prefix}{name}</div><div class="lm-metric-value')
        assert f'>{card["reading"]}</div><div class="lm-indicator-plain">{esc(card["plain"])}</div>' in piece
        assert f'<span>{card["n_line"]}</span>' in piece and str(card["n"]) in card["n_line"]
        rows = re.findall(r'<span class="lm-info-row"><strong>([^<]*)</strong>([^<]*)(?:</span>|$)', info)
        assert rows == [(t("indicator.info.academic"), name), (t("indicator.info.source"), esc(card["reference"])),
                        (t("indicator.info.how"), esc(card["subline"])), (t("indicator.info.read"), t(f"indicator.{card['key']}.read"))]
        assert card["how"] == card["subline"]  # the old line, word for word, now behind the ⓘ
        status = {"ok": "status.ok", "small sample": "status.small", "not computable": "status.none"}[card["status"]]
        assert f'<span class="lm-dot lm-dot-' in piece and f"</span>{t(status)}</span>" in piece  # the status dot as before
    assert " · n = " not in grid  # the statistician's "n = 13 sale days" line is gone; the count is in the foot, in words


READING = re.compile(r'<div class="lm-metric-value[^"]*">([^<]*)</div>')
NUMBER = re.compile(r"[+-]?\d+(?:\.\d+)?%?")


def values(piece: str) -> set[float]:
    """Every number in ``piece`` as a value: +0.289 and 0.289 are the same number; 11.1% is 11.1."""
    return {float(token.rstrip("%")) for token in NUMBER.findall(piece)}


def constants(language: str, *prefixes: str) -> set[float]:
    """The numbers written into the table's sentences themselves (24 hours, top 10%, 90 days, 20 to a page …)."""
    from ledger_mirror.i18n import TABLES

    return set().union(*(values(re.sub(r"\{[^}]*\}", " ", value)) for key, value in TABLES[language].items() if key.startswith(prefixes)))


@pytest.mark.parametrize("name", ["checkup.headline", "checkup.indicator_grid", "mirror.table", "mirror.table.all_fields"])
def test_r6_every_number_on_the_page_is_the_one_it_was(demo, name):
    """57B R-6: the same sample, before (the golden file) and after: the big numbers are the same, in the same order;
    every number that was on the page still is; a number that was not is one written into the new sentences."""
    then, now = golden_sections()[name], rendered_sections(demo)[name]
    assert READING.findall(now) == READING.findall(then)
    assert values(then) <= values(now)
    assert values(now) - values(then) <= constants("en", "indicator.", "checkup.", "mirror.", "info."), values(now) - values(then)
    if name == "checkup.indicator_grid":  # the n under each card: "n = 13 sale days" then, "from 13 sale days" now
        assert [int(n) for n in re.findall(r" · n = (\d+) ", then)] == [int(n) for n in re.findall(r"<span>from (\d+) ", now)]


@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_the_plain_readings_are_made_only_of_the_cards_own_numbers(demo, language):
    from ledger_mirror.ui.data import checkup_cards

    for card in checkup_cards(demo.indicators, language):
        own = values(card["reading"] + " " + card["subline"])
        assert values(card["plain"]) <= own | constants(language, f"indicator.{card['key']}.plain"), (card["key"], card["plain"])


def test_the_headline_counts_are_labelled_plainly_and_are_the_same_counts(demo):
    then, now = golden_sections()["checkup.headline"], rendered_sections(demo)["checkup.headline"]
    labels = re.findall(r'<div class="lm-metric-label">([^<]*)</div>', now)
    assert labels == ["Trades you decided yourself", "Trades you wrote about", "Months on record"]
    assert re.findall(r'<div class="lm-metric-label">([^<]*)</div>', then) == ["Decision trades", "Trades with words", "Months covered"]
    zh = rendered_sections(demo, "zh-CN")["checkup.headline"]
    assert re.findall(r'<div class="lm-metric-label">([^<]*)</div>', zh) == ["你自己拿主意的交易", "写了话的交易", "记了多少个月"]


def test_the_details_are_folded_away_with_the_same_chart_and_counts():
    for page in run_pages("checkup_folds"):
        t = lambda key: text(page["language"], key)  # noqa: E731
        assert not page["exception"], page
        assert page["folds"] == [[t("checkup.details.title"), False]]  # one fold, closed until opened
        assert page["inside"]["kinds"] == ["html", "vega_lite_chart", "html"]  # the note, the monthly chart, the table beside it
        note, side = page["inside"]["html"]
        assert note == f'<p class="lm-card-sub">{t("checkup.details.sub").replace("&", "&amp;")}</p>'
        assert t("details.a6.title") in side and t("details.a1.title") in side
        assert page["cards"] == 6 and page["cards_inside"] == 0  # the six cards stay outside the fold


def test_the_details_head_section_is_the_folds_title_and_the_same_subtitle(demo):
    then, now = golden_sections()["checkup.details_head"], rendered_sections(demo)["checkup.details_head"]
    old_sub = re.search(r'<p class="lm-card-sub">[^<]*</p>', then).group(0)
    assert now == f"{text('en', 'checkup.details.title')}\n{old_sub}\n"
    assert text("zh-CN", "checkup.details.title").startswith("给懂行的人：细节")


@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_pages_one_and_two_carry_no_word_of_advice(demo, language):
    from html import unescape

    from ledger_mirror.agents.summarizer import violates

    for name, body in rendered_sections(demo, language).items():
        if name.startswith(("checkup.", "mirror.", "chart.")):
            words = re.sub(r'<td class="lm-words">[^<]*</td>', " ", body)  # the trader's own sentences are theirs, not the program's
            assert violates(unescape(re.sub(r"<[^>]+>", " ", words))) == [], name


# ---------------------------------------------------------------- S-6: both tables, the same new keys, in the two places 57B allows


PAGE_ONE_KEYS = [
    *(f"indicator.A{i}.question" for i in range(1, 7)),
    "indicator.A1.plain", "indicator.A2.plain", "indicator.A3.plain", "indicator.A4.plain", "indicator.A4.side", "indicator.A5.plain",
    "indicator.A6.plain", "indicator.A6.side", "indicator.plain.none", *(f"indicator.A{i}.read" for i in range(1, 7)),
    "indicator.academic", "indicator.n_line", "indicator.info.academic", "indicator.info.source", "indicator.info.how", "indicator.info.read",
]
PAGE_TWO_KEYS = [
    "mirror.quadrants.group.positive.activated", "mirror.quadrants.group.positive.calm", "mirror.quadrants.group.negative.activated",
    "mirror.quadrants.group.negative.calm", "mirror.quadrants.count_one", "mirror.quadrants.mood", "mirror.quadrants.info", "info.label",
    "mirror.crowd.info", "mirror.pager.prev", "mirror.pager.next", "mirror.pager.where", "mirror.pager.jump", "mirror.pager.option",
]


def test_the_new_words_are_in_both_tables_right_below_the_two_lines_57b_names():
    """57B 〇-5: new keys only right below ``indicator.not_enough`` (page 1) and ``mirror.quadrants.sub`` (page 2),
    in both tables, so the three branches of W18 meet without a conflict in the tables."""
    from ledger_mirror.i18n import TABLES
    from tests.test_i18n import placeholders

    for language, table in TABLES.items():
        keys = list(table)
        for anchor, added in (("indicator.not_enough", PAGE_ONE_KEYS), ("mirror.quadrants.sub", PAGE_TWO_KEYS)):
            start = keys.index(anchor) + 1
            assert keys[start:start + len(added)] == added, (language, anchor)
        for key in PAGE_ONE_KEYS + PAGE_TWO_KEYS:
            assert placeholders(table[key]) == placeholders(TABLES["en"][key]), (language, key)
