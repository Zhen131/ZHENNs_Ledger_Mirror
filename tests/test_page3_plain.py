"""55B S-3 to S-6: page 3 said plainly — what the sentence was read as, the program's sentence under the light and
its ⓘ, the small tables, the model's paragraph under a title (the program's sentences when it fell back). The HTML
pieces are built without Streamlit; the page itself runs in a child process (``tests.page3_plain_runs``)."""

from __future__ import annotations

import json
import re
from html import escape, unescape
import subprocess
import sys
from collections import Counter
from importlib.util import find_spec
from pathlib import Path

import pytest

from ledger_mirror import i18n
from ledger_mirror.agents.client import LocalModel
from ledger_mirror.i18n import EN, SAME_IN_EVERY_LANGUAGE, text
from ledger_mirror.ui import components
from ledger_mirror.ui.data import LookResult, run_look
from ledger_mirror.verdict import Light, Usual
from tests.test_i18n import _facts_table
from tests.test_model_sheet import _table_51d
from tests.test_verdict import RIGHT, WRONG, _book

ROOT = Path(__file__).resolve().parents[1]
NUMBER = re.compile(r"[+-]?\d+(?:\.\d+)?%?")


def look(monkeypatch, stated: dict, table, language: str = "zh-CN", paragraph: str = "照你写的话看，就是这样。") -> LookResult:
    fields = {"valence": "unstated", "arousal": "unstated", "expectation": "unstated", "intent": "unstated", "reason": "unstated",
              "horizon": "unstated", "assets_mentioned": [], "summary_en": "-", "evidence": []}
    evidence = [{"field": name, "quote": "随便"} for name in stated]  # the pipeline keeps a field only with a quote from the sentence
    answers = {"extractor": {**fields, **stated, "evidence": evidence}, "checker": {"supported": True, "reason": "fine"}}
    monkeypatch.setattr(LocalModel, "chat_json", lambda self, agent, system, user, schema, temperature, seed=7: answers[agent])
    monkeypatch.setattr(LocalModel, "chat_text", lambda self, agent, system, user, temperature, seed=7: paragraph)
    result = run_look("随便一句", table, language=language)
    assert isinstance(result, LookResult)
    return result


# ---------------------------------------------------------------- P-3: what the sentence was read as


READ_WIDE = {"valence": "positive", "arousal": "activated", "intent": "buy", "reason": "social", "horizon": "weeks"}


@pytest.mark.parametrize("language, used, left, horizon, note", [
    ("zh-CN", ("情绪好坏：正面", "打算：买入"), ("情绪强弱：激动", "理由：别人说的"), "期限：几周", "为了凑够次数，这几格没用上"),
    ("en", ("valence: positive", "intent: buy"), ("arousal: activated", "reason: social"), "horizon: weeks", "left out to find enough similar moments"),
])
def test_found_by_is_solid_left_out_is_dashed_the_horizon_apart_and_unstated_not_shown(monkeypatch, language, used, left, horizon, note):
    """The table's trades state only valence and intent, so the arousal and the reason had to be left out to find any."""
    result = look(monkeypatch, READ_WIDE, _book([WRONG] * 20, [RIGHT] * 60), language)
    assert result.matched_on == ["valence", "intent"] and result.said == "weeks"
    html = components.reading_html(result, language)
    assert html.startswith(f'<div class="lm-read"><span class="lm-read-title">{text(language, "plain.read.title")}</span>')
    for tag in used:
        assert f'<span class="lm-tag lm-tag-used">{tag}</span>' in html
    group = f'<span class="lm-read-group">{"".join(f"<span class=\"lm-tag lm-tag-left\">{tag}</span>" for tag in left)}<span class="lm-read-note">{note}</span></span>'
    assert group in html
    assert f'<span class="lm-read-group lm-read-horizon"><span class="lm-tag lm-tag-horizon">{horizon}</span>' in html
    assert html.count('class="lm-tag ') == 5  # expectation, certainty, self-control are not stated: not shown
    for name in ("expectation", "certainty", "self_control"):
        assert i18n.field_label(language, name) not in html


def test_nothing_found_even_by_one_field_is_said_so(monkeypatch):
    result = look(monkeypatch, {"valence": "neutral", "reason": "news"}, _book([WRONG] * 20, [RIGHT] * 60))
    html = components.reading_html(result, "zh-CN")
    assert result.matched_on == [] and 'lm-tag-used' not in html
    assert '<span class="lm-tag lm-tag-left">情绪好坏：中性</span><span class="lm-tag lm-tag-left">理由：消息</span><span class="lm-read-note">你的记录里没有一笔对得上这几格</span>' in html


def test_a_sentence_that_states_nothing_says_so(monkeypatch):
    html = components.reading_html(look(monkeypatch, {}, _book([WRONG] * 20, [RIGHT] * 60)), "zh-CN")
    assert 'class="lm-tag ' not in html and "没有一格能装下" in html


# ---------------------------------------------------------------- P-4: the sentence under the light, every number the light's


@pytest.mark.parametrize("language, sentence", [
    ("zh-CN", "像这样的买入，过去满 30 天的有 119 笔，对了 27 笔（22.7%）；你平时的买入满 30 天的有 844 笔，对了 376 笔（44.5%）。"),
    ("en", "Buys like this one: of 119 with a 30-day score, 27 turned out right (22.7%). All your buys: of 844 with a 30-day score, 376 turned out right (44.5%)."),
])
def test_the_sentence_under_the_light_carries_the_lights_numbers(monkeypatch, language, sentence):
    result = look(monkeypatch, {"valence": "positive", "intent": "buy"}, _table_51d(), language)
    light = result.light
    assert (light.level, light.days, light.group_due, light.group_right, light.usual.due, light.usual.right) == ("worse", 30, 119, 27, 844, 376)
    assert components.conclusion(light, "look", language) == sentence
    card = components.look_result_html(result, language)[0]
    assert card.startswith('<div class="lm-card lm-light-card"><div class="lm-light lm-light-worse">') and f'<p class="lm-conclusion">{sentence}</p></div>' in card


@pytest.mark.parametrize("language, sentence", [
    ("zh-CN", "像这样的买入，满 30 天的只有 3 笔，太少，不下结论。"),
    ("en", "Buys like this one: only 3 with a 30-day score, too few to judge."),
])
def test_too_few_is_said_and_nothing_more(monkeypatch, language, sentence):
    result = look(monkeypatch, {"valence": "positive", "intent": "buy"}, _book([WRONG] * 3, [RIGHT] * 60), language)
    assert result.light.level == "too_few" and components.conclusion(result.light, "look", language) == sentence


def test_the_diarys_sentence_counts_entries_and_says_had_you_acted():
    light = Light(kind="sell", days=90, level="better", group_due=10, group_right=8, usual=Usual(due=40, right=20, mean=0.01))
    assert components.conclusion(light, "journal", "zh-CN") == "像这样的日记（偏卖），过去满 90 天的有 10 条，照着做了对 8 条（80.0%）；你平时偏卖的日记满 90 天的有 40 条，照着做了对 20 条（50.0%）。"
    assert components.conclusion(light, "journal", "en").startswith("Diary entries like this one, leaning to selling: of 10 with a 90-day score, 8 would have turned out right (80.0%).")


@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_the_info_mark_explains_the_draw_and_opens_on_hover_or_focus_in_css_alone(language):
    html = components.how_judged("buy", language)
    # 55B 第五节 S-10: the very mark of pages 1 and 2 (57's ``info_tip``), the note unchanged
    assert html.startswith(f'<span class="lm-info lm-info-title" tabindex="0" aria-label="{text(language, "info.label")}"><span class="lm-info-mark" aria-hidden="true">i</span><span class="lm-info-box" role="tooltip">')
    note = text(language, "plain.how.text", kind=text(language, "verdict.kind.buy"), draws=2000, tail="2.5%")
    assert html == components.info_tip([(None, note)], "title", language)
    assert "2000" in html and "2.5%" in html and "<script" not in html
    if language == "zh-CN":
        assert "从你平时所有的买入里，随机抽同样多笔，抽 2000 次" in html and "置换检验" in html and "蒙特卡洛" in html
    from ledger_mirror.ui.theme import CSS

    assert ".lm-info:hover .lm-info-box, .lm-info:focus .lm-info-box, .lm-info:focus-within .lm-info-box { display: block; }" in CSS
    assert ".lm-info-box { display: none; position: absolute;" in CSS and "lm-how" not in CSS


# ---------------------------------------------------------------- P-5: the small tables


def rows_of(table_html: str) -> list[list[str]]:
    return [re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row) for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table_html)]


@pytest.mark.parametrize("horizon, days, shown", [("weeks", 30, [7, 30, 90]), ("intraday", 1, [1, 7, 30, 90]), ("years", 120, [7, 30, 90, 120])])
def test_the_table_has_a_row_per_horizon_the_lights_marked_and_your_usual_under_it(monkeypatch, horizon, days, shown):
    result = look(monkeypatch, {"valence": "positive", "intent": "buy", "horizon": horizon}, _table_51d())
    html = components.trades_card(result.block, result.light.days, "zh-CN")
    table = re.search(r'<table class="lm-table lm-plain-table">.*?</table>', html).group(0)
    rows = rows_of(table)
    assert rows[0] == ["期限", "到期", "对了", "对的比例", "平均", "最低", "最高"]
    assert [row[0] for row in rows[1:]] == [f"{d} 天" for d in shown]
    assert re.findall(r'<tr class="lm-plain-on"><td class="lm-field">([^<]*)</td>', table) == [f"{days} 天"]
    numbers = result.block.kinds["buy"].horizons
    for row, d in zip(rows[1:], shown):
        h = numbers[d]
        assert row[1:] == [str(h.due), str(h.right), f"{h.right / h.due * 100:.1f}%", f"{h.mean * 100:+.1f}%", f"{h.worst * 100:+.1f}%", f"{h.best * 100:+.1f}%"]
    usual = result.light.usual
    assert f'<p class="lm-plain-usual">你平时的买入 · {days} 天：到期 {usual.due} 笔，对了 {usual.right} 笔（{usual.right / usual.due * 100:.1f}%），平均 {usual.mean * 100:+.1f}%</p>' in html
    assert "<p class=\"lm-plain-line\">一共 119 笔相似，全是买入。</p>" in html


def test_both_types_get_a_table_each_the_main_lights_first_with_the_too_recent_counted():
    from ledger_mirror.look import build_look
    from ledger_mirror.schema import NoteFields
    from ledger_mirror.ui.data import block_of

    for intent, first in (("unstated", "买入"), ("sell", "卖出")):
        built = build_look(NoteFields.model_validate({"valence": "positive", "intent": intent}), _facts_table())
        block = block_of(built.facts, built.lights, built.main, "zh-CN")
        html = components.trades_card(block, built.days, "zh-CN")
        assert html.count('<table class="lm-table lm-plain-table">') == 2
        assert re.findall(r'<p class="lm-plain-kind">([^<]*)</p>', html) == ([first, "卖出" if first == "买入" else "买入"])
        assert "一共 6 笔相似：买入 4 笔，卖出 2 笔。其中 1 笔太近，还算不出成绩。" in html


def test_fewer_than_three_give_the_dates_and_no_table_none_says_none(monkeypatch):
    few = look(monkeypatch, {"valence": "positive", "intent": "buy"}, _book([WRONG] * 2, [RIGHT] * 60))
    html = components.trades_card(few.block, few.light.days, "zh-CN")
    assert "<table" not in html and "过去的相似时刻：2 笔（按 情绪好坏=正面、打算=买入 匹配），日期 2025-01-01、2025-01-02。" in html
    none = look(monkeypatch, {"valence": "neutral"}, _book([WRONG] * 2, [RIGHT] * 60))
    assert "<table" not in components.trades_card(none.block, none.light.days, "zh-CN") and "你的记录里没有找到" in components.trades_card(none.block, 30, "zh-CN")


# ---------------------------------------------------------------- P-9 for the new pieces: no English in Chinese, the same numbers


def new_pieces(result: LookResult, language: str) -> list[str]:
    pieces = [components.reading_html(result, language), components.look_result_html(result, language)[0],
              components.trades_card(result.block, result.light.days, language), components.model_head(language), components.fallback_card(result, language)]
    if result.journal_block is not None:
        pieces.append(components.journal_card(result.journal_block, result.light.days, language))
    return pieces


@pytest.mark.parametrize("stated, table", [
    ({"valence": "positive", "intent": "buy"}, "51d"), ({"valence": "positive", "intent": "sell", "horizon": "years"}, "facts"),
    ({"valence": "positive", "intent": "buy", "arousal": "activated", "horizon": "intraday"}, "51d"), ({"valence": "positive"}, "few"),
])
def test_the_new_pieces_in_chinese_leak_no_english_and_carry_the_same_numbers(monkeypatch, stated, table):
    book = {"51d": _table_51d, "facts": _facts_table, "few": lambda: _book([WRONG] * 2, [RIGHT] * 9)}[table]()
    monkeypatch.setattr(i18n, "MISSING", set())
    english = new_pieces(look(monkeypatch, stated, book, "en", "fine"), "en")
    chinese = new_pieces(look(monkeypatch, stated, book, "zh-CN", "fine"), "zh-CN")
    for en, zh in zip(english, chinese):
        assert Counter(NUMBER.findall(unescape(en))) == Counter(NUMBER.findall(unescape(zh))), (en, zh)
    rendered = "\n".join(chinese)
    leaks = [(key, part) for key, sentence in EN.items() if key not in SAME_IN_EVERY_LANGUAGE
             for part in re.split(r"\{[^}]*\}", sentence) if len(part) >= 12 and part in rendered]
    assert not leaks and i18n.MISSING == set()


def test_nothing_the_new_pieces_say_trips_the_advice_guard_or_the_new_guards(monkeypatch):
    from ledger_mirror.agents.summarizer import comparison_problems, violates

    for language in ("zh-CN", "en"):
        result = look(monkeypatch, {"valence": "positive", "intent": "buy"}, _table_51d(), language, "fine")
        for piece in new_pieces(result, language)[:3]:
            words = re.sub(r"<[^>]+>", " ", piece)
            assert violates(words) == [], (language, piece)
        assert comparison_problems(components.conclusion(result.light, "look", language)) == []


# ---------------------------------------------------------------- P-7 and S-6 on the page: the model's title; the fallback in one line


def page(scenario: str) -> list[dict]:
    if find_spec("streamlit") is None:
        pytest.skip("the [ui] extra is not installed")
    done = subprocess.run([sys.executable, "-m", "tests.page3_plain_runs", scenario], cwd=ROOT, capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_when_the_paragraph_falls_back_the_page_says_so_in_one_line_and_folds_the_long_template():
    for seen in page("advising"):
        language = seen["language"]
        t = lambda key, **values: text(language, key, **values)  # noqa: E731
        assert not seen["exception"] and seen["expanders"] == [[t("plain.raw.title"), False]]
        top = seen["top"]
        head = top.index(f'<p class="lm-model-title">{t("plain.model.title")}</p>')
        fallback = top[head + 1]
        assert fallback.startswith(f'<div class="lm-accent-card"><p>{escape(t("plain.model.fallback"))}</p><p>{escape(t("plain.too_few.buy", days=30, due=3))}</p>'
                                   f'<p>{escape(t("plain.too_few.journal_buy", days=30, due=1))}</p><p class="lm-disclaimer">')
        assert t("look.source.template") in fallback and t("template.many", n=3) not in fallback
        long_template = [html for html in seen["folded"] if html.startswith('<div class="lm-accent-card">')]
        assert len(long_template) == 1 and t("template.many", n=3) in long_template[0] and seen["folded"][-1] == long_template[0]
        assert not any(t("template.many", n=3) in html for html in top)
        assert len(seen["folded"]) == 4  # the fields, the facts, the diary's card as before, then the template's paragraph


def test_when_the_model_passes_the_raw_records_hold_the_three_old_cards_only():
    for seen in page("scripted"):
        t = lambda key, **values: text(seen["language"], key, **values)  # noqa: E731
        assert not seen["exception"] and len(seen["folded"]) == 3
        assert [re.search(r'<p class="lm-card-title">([^<]*)</p>', html).group(1) for html in seen["folded"]] == [t("look.fields.title"), t("look.facts.title"), t("journal.title")]
        assert seen["top"][seen["top"].index(f'<p class="lm-model-title">{t("plain.model.title")}</p>') + 1].startswith('<div class="lm-accent-card"><p>You have been here before')


# ---------------------------------------------------------------- 55B 第五节 S-12: the light's type has none among the similar ones, the other has


ONLY_OTHER = {
    ("trades", "zh-CN"): "像这样的交易里没有卖出的；下面列的是买入的那 20 笔，只给你看，这次不下结论。",
    ("trades", "en"): "The similar trades hold no sells; the table below shows the 20 buys among them, for you to see — no verdict this time.",
    ("journal", "zh-CN"): "像这样的日记里没有偏买的；下面列的是偏卖的那 172 条，只给你看，这次不下结论。",
    ("journal", "en"): "None of the similar diary entries leans to buying; the table below shows the 172 leaning to selling, for you to see — no verdict this time.",
}


@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_s12_a_sentence_to_sell_whose_similar_trades_are_all_buys_says_so(monkeypatch, language):
    """The light follows the intent (sell); the similar trades found by valence alone are the twenty positive buys."""
    result = look(monkeypatch, {"valence": "positive", "intent": "sell"}, _book([WRONG] * 20, [RIGHT] * 60), language, "fine")
    assert result.light.kind == "sell" and result.light.level == "too_few" and set(result.block.kinds) == {"buy"}
    card = components.look_result_html(result, language)[0]
    assert f'<p class="lm-conclusion">{escape(ONLY_OTHER[("trades", language)])}</p>' in card
    assert text(language, "verdict.level.too_few") in card  # the light itself is as it was
    assert escape(ONLY_OTHER[("trades", language)]) in components.fallback_card(result, language)
    table = components.trades_card(result.block, 30, language)
    assert table.count("lm-plain-table") == 1 and text(language, "plain.count.buy", n=20) in table  # the table below: the buys, unchanged


@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_s12_a_diary_leaning_to_buy_with_only_selling_entries_says_so(language):
    from ledger_mirror.look import HorizonFacts
    from ledger_mirror.ui.data import Block, KindNumbers

    lights = {"buy": Light(kind="buy", days=30, level="too_few", group_due=0, group_right=0, usual=Usual(due=692, right=299, mean=-0.022)),
              "sell": Light(kind="sell", days=30, level="worse", group_due=167, group_right=50, usual=Usual(due=417, right=242, mean=0.027))}
    block = Block(matched=206, dates=[], fields="", min_group=3, main="buy", neither=34, lights=lights,
                  kinds={"sell": KindNumbers("sell", 172, 1, {30: HorizonFacts(due=167, right=50, mean=-0.075, worst=-0.6, best=0.404)})})
    card = components.journal_card(block, 30, language)
    assert f'<p class="lm-conclusion">{escape(ONLY_OTHER[("journal", language)])}</p>' in card
    assert text(language, "verdict.level.too_few") in card and "167" in card  # the diary's light and the selling table, unchanged


def test_s12_the_sentence_stays_as_it_was_when_the_lights_type_is_there(monkeypatch):
    result = look(monkeypatch, {"valence": "positive", "intent": "buy"}, _table_51d(), "zh-CN", "fine")
    assert components.conclusion_for(result.light, result.block, "look", "zh-CN") == components.conclusion(result.light, "look", "zh-CN")
    few = look(monkeypatch, {"valence": "positive", "intent": "sell"}, _book([WRONG] * 2, [RIGHT] * 60), "zh-CN", "fine")
    assert few.block.kinds == {} and components.conclusion_for(few.light, few.block, "look", "zh-CN") == "像这样的卖出，满 30 天的只有 0 笔，太少，不下结论。"
