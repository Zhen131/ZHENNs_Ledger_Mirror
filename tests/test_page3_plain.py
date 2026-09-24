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
