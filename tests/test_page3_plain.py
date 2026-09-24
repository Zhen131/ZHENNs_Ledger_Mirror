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
    assert html.startswith(f'<span class="lm-how" tabindex="0" role="button" aria-label="{text(language, "plain.how.label")}">ⓘ<span class="lm-how-tip" role="tooltip">')
    assert "2000" in html and "2.5%" in html and "<script" not in html
    if language == "zh-CN":
        assert "从你平时所有的买入里，随机抽同样多笔，抽 2000 次" in html and "置换检验" in html and "蒙特卡洛" in html
    from ledger_mirror.ui.theme import CSS

    assert ".lm-how:hover .lm-how-tip, .lm-how:focus .lm-how-tip, .lm-how:focus-within .lm-how-tip { display: block; }" in CSS
    assert ".lm-how-tip { display: none; position: absolute;" in CSS
