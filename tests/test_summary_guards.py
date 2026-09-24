"""The summarizer's two new guards (52B S-3, 05D C0-7): percentages and verdicts. A scripted model, no Ollama."""

from __future__ import annotations

import pytest

from ledger_mirror.agents.client import LocalModel
from ledger_mirror.agents.summarizer import SYSTEM, WRITE_IN, percent_problems, problems_message, verdict_problems
from ledger_mirror.look import build_look, look_template
from ledger_mirror.schema import NoteFields
from ledger_mirror.ui.data import LookResult, run_look
from tests.test_verdict import RIGHT, WRONG, _book

NOTE = "好开心，又买一点。"
FIELDS = {
    "extractor": {
        "valence": "positive", "arousal": "unstated", "expectation": "unstated", "intent": "buy", "reason": "unstated", "horizon": "unstated",
        "assets_mentioned": [], "summary_en": "Happy; buying a little more.",
        "evidence": [{"field": "valence", "quote": "好开心"}, {"field": "intent", "quote": "买一点"}],
    },
    "checker": {"supported": True, "reason": "fine"},
}
# 55B 第五节 S-8: the model reads no number and may write none, so the clean paragraph carries none; each mutant
# adds exactly the one mistake it is named for (the facts' mean is -5.0%: +5.0% is its flipped sign).
CLEAN = "You have been here before, judging by what you wrote. Verdict for buys: worse than your usual."
MUTANTS = {
    "an extra percentage": CLEAN.replace("what you wrote.", "what you wrote, about 37.0% below the rest."),
    "a flipped sign": CLEAN.replace("what you wrote.", "what you wrote, mean score +5.0%."),
    "the opposite verdict": CLEAN.replace("worse than your usual", "better than your usual"),
}


@pytest.fixture
def table():
    return _book([WRONG] * 20, [RIGHT] * 60 + [WRONG] * 20)


def look_with(monkeypatch, table, drafts: list[str], language: str = "en"):
    prompts: list[str] = []

    def chat_text(self, agent, system, user, temperature, seed=7):
        assert system == SYSTEM
        prompts.append(user)
        return drafts.pop(0) if len(drafts) > 1 else drafts[0]

    monkeypatch.setattr(LocalModel, "chat_json", lambda self, agent, system, user, schema, temperature, seed=7: FIELDS[agent])
    monkeypatch.setattr(LocalModel, "chat_text", chat_text)
    return run_look(NOTE, table, language=language), prompts


def test_the_sheet_behind_the_mutants_says_worse_with_those_numbers(table):
    look = build_look(NoteFields.model_validate({"valence": "positive", "intent": "buy"}), table)
    sheet = look.sheet()
    assert look.light.level == "worse" and "Verdict for buys: worse than your usual." in sheet
    assert "mean score -5.0%" in sheet and "(60.0%), mean score +1.0%" in sheet and "+5.0%" not in sheet and "37.0%" not in sheet
    assert problems_message(CLEAN, sheet) == ""


# ---------------------------------------------------------------- P-5: three mutants fall back to the template, the clean one is kept


@pytest.mark.parametrize("name", list(MUTANTS))
def test_a_mutant_paragraph_is_rewritten_once_then_replaced_by_the_template(monkeypatch, table, name):
    result, prompts = look_with(monkeypatch, table, [MUTANTS[name]])
    look = build_look(NoteFields.model_validate({"valence": "positive", "intent": "buy"}), table)
    assert isinstance(result, LookResult) and result.source == "template" and len(prompts) == 2
    assert result.paragraph == look_template(look) and result.paragraph.endswith("Compared by the 30-day score with all your buys: worse than your usual.")
    named = {"an extra percentage": "(37.0%)", "a flipped sign": "(+5.0%)", "the opposite verdict": "(better than your usual)"}[name]
    assert prompts[1].startswith(prompts[0] + "\n\nYour previous draft ") and named in prompts[1]


def test_the_clean_paragraph_is_kept(monkeypatch, table):
    result, prompts = look_with(monkeypatch, table, [CLEAN])
    assert result.source == "model" and result.paragraph == CLEAN and len(prompts) == 1


def test_a_mutant_fixed_on_the_rewrite_is_kept(monkeypatch, table):
    result, prompts = look_with(monkeypatch, table, [MUTANTS["a flipped sign"], CLEAN])
    assert result.source == "model" and result.paragraph == CLEAN and len(prompts) == 2


def test_the_chinese_paragraph_is_held_to_the_same_guards(monkeypatch, table):
    from ledger_mirror.i18n import text

    clean = "照你写的话看，你以前来过这里。买入的结论：比平时差。"  # 55B 第五节 S-8: no number
    result, prompts = look_with(monkeypatch, table, [clean], "zh-CN")
    assert result.source == "model" and result.paragraph == clean and prompts[0].endswith(WRITE_IN["zh-CN"])
    wrong_sign = clean.replace("你以前来过这里。", "你以前来过这里，平均成绩 +5.0%。")  # the facts' mean is -5.0%
    wrong_share = clean.replace("你以前来过这里。", "你以前来过这里，你平时的买入对了 61.0%。")  # the facts' usual share is 60.0%
    for bad in (wrong_sign, clean.replace("比平时差", "比平时好"), wrong_share, clean + "次数太少，不下结论。"):
        result, prompts = look_with(monkeypatch, table, [bad], "zh-CN")
        assert result.source == "template" and len(prompts) == 2, bad
        assert result.paragraph.endswith("按 30 天成绩，和你所有的买入比：比平时差。") and result.disclaimer == text("zh-CN", "look.disclaimer")


def test_advice_alone_is_asked_back_in_the_words_it_always_was(monkeypatch, table):
    result, prompts = look_with(monkeypatch, table, ["You should wait.", CLEAN])
    assert result.source == "model" and prompts[1] == prompts[0] + "\n\nYour previous draft contained advice words (you should). Rewrite it with facts only."


def test_the_instructions_name_the_rule_and_the_four_chinese_words():
    assert SYSTEM.endswith("\n6. If the fact sheet gives a verdict, say it in the fact sheet's exact words; never reach a verdict of your own.")
    for words in ("「比平时差」", "「比平时好」", "「看不出差别」", "「次数太少，不下结论」", "照原话说，不要自己下结论"):
        assert words in WRITE_IN["zh-CN"]


# ---------------------------------------------------------------- the two guards on their own


def test_percent_guard_reads_signs_and_numbers_not_spelling():
    sheet = "mean score +2.0%, worst -5.0%, best +0.4%; your usual (44.5%)."
    assert percent_problems("最高 +2.0%，平均 2%，最低 -5.0%，还有 5.0 %，44.5％，+44.5%", sheet) == []
    assert percent_problems("最高 -2.0%", sheet) == ["-2.0%"]  # 05D: the best of +2.0% written as -2.0%
    assert percent_problems("worst +5.0% and −44.5%", sheet) == ["+5.0%", "−44.5%"]
    assert percent_problems("up 3.1%", sheet) == ["3.1%"]
    assert percent_problems("no percentage at all", sheet) == []


def test_verdict_guard_allows_the_sheets_levels_in_either_language_and_nothing_else():
    sheet = "Verdict for buys: worse than your usual.\nVerdict for sells: too few to judge."
    assert verdict_problems("Worse than your usual for buys; sells too few to judge. 比平时差。次数太少，不下结论。", sheet) == []
    assert verdict_problems("better than your usual", sheet) == ["better than your usual"]
    assert verdict_problems("这组看不出差别，也比平时好", sheet) == ["比平时好", "看不出差别"]
    assert verdict_problems("It was no clear difference from your usual.", "no verdict here") == ["no clear difference from your usual"]
