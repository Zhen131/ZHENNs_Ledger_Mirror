"""55B S-1, S-2: the model reads only the light's horizon, and two more guards hold its paragraph to that
sheet — every whole number is one the sheet states, and comparisons are made only in the verdict's fixed
words. A scripted model, no Ollama."""

from __future__ import annotations

from datetime import timedelta

import pytest

from ledger_mirror import outcomes
from ledger_mirror.agents.client import LocalModel
from ledger_mirror.look import build_look, look_template, model_lines
from ledger_mirror.ui.data import LookResult, load_demo, run_look
from tests.conftest import SAMPLE, utc, write_cached_candles
from tests.test_journal import JOURNAL, JOURNAL_FIELDS
from tests.test_no_journal_golden import FIELDS, FIXED_NOW, NOTE
from tests.test_ui_data import write_fields
from tests.test_verdict import RIGHT, WRONG, _book, thought

OTHER_HORIZONS = ("1-day", "7-day", "30-day", "90-day", "120-day", "1 days", "7 days", "30 days", "90 days", "120 days")


def only_the_lights_horizon(sheet: str, days: int) -> None:
    assert f"{days}-day" in sheet
    for other in OTHER_HORIZONS:
        if not other.startswith(f"{days}-") and not other.startswith(f"{days} "):
            assert other not in sheet, other
    for gone in ("worst", "best", "too recent", "carry no words"):
        assert gone not in sheet, gone


# ---------------------------------------------------------------- S-1: what the sheet holds


def test_a_thought_that_says_seven_days_gets_a_sheet_with_seven_days_only():
    """「七天内会赚」 is extracted as horizon = days: the sheet holds the 7-day numbers and no other horizon."""
    look = build_look(thought(valence="positive", intent="buy", expectation="up", horizon="days"), _book([WRONG] * 20, [RIGHT] * 60 + [WRONG] * 20))
    sheet = look.model_sheet()
    assert look.days == 7
    only_the_lights_horizon(sheet, 7)
    assert sheet.splitlines() == [
        "What you wrote just now, in fields: valence=positive, intent=buy, expectation=up",
        "Similar past moments: 20, matched on valence=positive, intent=buy.",
        "Of those, 20 were buys.",
        "  7-day scores: 20 due, 0 turned out right (0.0%), mean score -5.0%.",
        "Your usual buys: 100 with a 7-day score, 60 turned out right (60.0%), mean score +1.0%.",
        "Verdict for buys: worse than your usual.",
    ]
    assert "30 days later" in look.sheet() and "90 days later" in look.sheet()  # the old sheet is untouched


@pytest.mark.parametrize("horizon, days", [("intraday", 1), ("weeks", 30), ("months", 90), ("years", 120)])
def test_every_horizon_gets_its_own_numbers_only(horizon, days):
    look = build_look(thought(valence="positive", intent="buy", horizon=horizon), _book([WRONG] * 20, [RIGHT] * 60 + [WRONG] * 20, sells=(RIGHT, WRONG)))
    only_the_lights_horizon(look.model_sheet(), days)


def test_both_types_each_get_their_line_and_the_diary_its_block(tmp_path, sample_backup, fake_store):
    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    demo = load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=FIXED_NOW, journal=JOURNAL, journal_fields=JOURNAL_FIELDS)
    from ledger_mirror.schema import NoteFields

    look = build_look(NoteFields.model_validate({"valence": "positive"}), demo.table, demo.journal)
    sheet = look.model_sheet()
    only_the_lights_horizon(sheet.replace("Had you acted on them, the 30-day", ""), 30)
    assert "Of those, " in sheet and "Verdict for buys:" in sheet and "Verdict for diary entries" in sheet
    assert sheet == "\n".join(model_lines(look, "en"))
    assert all(line in look.sheet() for line in sheet.splitlines() if "-day scores:" not in line)  # every other line is one of the old sheet's


def test_too_few_similar_ones_give_the_dates_and_no_scores():
    look = build_look(thought(valence="positive", intent="buy"), _book([WRONG] * 2, [RIGHT] * 10))
    sheet = look.model_sheet()
    assert "Similar past moments: 2 (matched on valence=positive, intent=buy), on 2025-01-01, 2025-01-02." in sheet
    assert "-day scores:" not in sheet and "Verdict for buys: too few to judge." in sheet


def test_the_chinese_wording_carries_the_same_numbers():
    import re
    from collections import Counter

    look = build_look(thought(valence="positive", intent="buy", horizon="years"), _book([RIGHT] * 20, [RIGHT] * 20 + [WRONG] * 60))
    number = re.compile(r"[+-]?\d+(?:\.\d+)?%?")
    assert Counter(number.findall(look.model_sheet())) == Counter(number.findall("\n".join(model_lines(look, "zh-CN"))))
    assert "  120 天后：20 笔到期，20 笔对了（100.0%），平均成绩 +5.0%。" in model_lines(look, "zh-CN")


# ---------------------------------------------------------------- S-1: the page and the command line both hand the model this sheet


def recording_model(monkeypatch, answer: str = "You have been here 3 times before, judging by what you wrote.") -> list[str]:
    prompts: list[str] = []
    monkeypatch.setattr(LocalModel, "chat_json", lambda self, agent, system, user, schema, temperature, seed=7: FIELDS[agent])
    monkeypatch.setattr(LocalModel, "chat_text", lambda self, agent, system, user, temperature, seed=7: prompts.append(user) or answer)
    return prompts


def test_the_page_hands_the_model_the_model_sheet(tmp_path, sample_backup, fake_store, monkeypatch):
    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    demo = load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=FIXED_NOW, journal=JOURNAL, journal_fields=JOURNAL_FIELDS)
    prompts = recording_model(monkeypatch)
    result = run_look(NOTE, demo.table, language="zh-CN", journal=demo.journal)
    assert isinstance(result, LookResult) and result.source == "model" and len(prompts) == 1
    from ledger_mirror.schema import NoteFields

    look = build_look(NoteFields.model_validate(FIELDS["extractor"]), demo.table, demo.journal)
    assert prompts[0].startswith("Fact sheet:\n" + look.model_sheet() + "\n\nWrite the mirror.")
    only_the_lights_horizon(prompts[0].split("\n\nWrite the mirror.")[0].replace("Had you acted on them, the 30-day", ""), 30)


def test_the_command_line_hands_the_model_the_model_sheet_and_prints_the_old_one(tmp_path, sample_backup, monkeypatch, capsys):
    from ledger_mirror.cli import main

    fields = tmp_path / "notes_fields.jsonl"
    write_fields(fields, sample_backup)
    data_dir = tmp_path / "cli"
    write_cached_candles(data_dir, ("BTC", "SOL", "ETH", "DOGE"), utc(2024, 12, 1), FIXED_NOW)
    monkeypatch.setattr(outcomes, "coverage_window", lambda moments, days: (min(moments) - timedelta(days=1), FIXED_NOW))
    prompts = recording_model(monkeypatch)
    assert main(["--data-dir", str(data_dir), "--offline", "look", str(SAMPLE), NOTE, "--fields", str(fields)]) == 0
    out = capsys.readouterr().out
    sheet = prompts[0].split("Fact sheet:\n", 1)[1].split("\n\nWrite the mirror.")[0]
    only_the_lights_horizon(sheet, 30)
    assert "  30-day scores: 3 due, 0 turned out right (0.0%), mean score -939.7%." in sheet
    assert "  7 days later: 3 due, 0 turned out right" in out and "worst -2426.1%" in out  # what `look` prints is the old sheet
    assert "Mirror (model):\nYou have been here 3 times before" in out


# ---------------------------------------------------------------- S-2: the two new guards, through the page (a scripted model)


def _table_51d():
    """51D's case in miniature: 119 similar buys, 40 right at 7 days but 27 at 30; 725 more buys, 349 of them right
    at every horizon — so the usual at 30 days is 844 due, 376 right (44.5%), and the light is worse."""
    import pandas as pd

    from ledger_mirror.mirror import mirror_table
    from ledger_mirror.schema import NoteFields
    from ledger_mirror.verdict import LOOK_HORIZONS

    def scores(right_at: dict[int, bool]) -> dict:
        return {f"score_{h}d": RIGHT if right_at[h] else WRONG for h in LOOK_HORIZONS}

    rows = []
    for i in range(119):
        right_at = {1: i < 50, 7: i < 40, 30: i < 27, 90: i < 50, 120: i < 50}
        rows.append((f"g{i}", "positive", scores(right_at)))
    for i in range(725):
        rows.append((f"o{i}", "negative", scores({h: i < 349 for h in LOOK_HORIZONS})))
    scored = pd.DataFrame([
        {"trade_id": i, "occurred_at": f"2025-01-{1 + n % 28:02d}", "asset_symbol": "BTC", "type": "buy", "has_words": True, "non_decision": False, **s}
        for n, (i, _, s) in enumerate(rows)
    ])
    fields = {i: NoteFields.model_validate({"valence": v, "intent": "buy"}) for i, v, _ in rows}
    return mirror_table(scored, fields, {}, horizons=LOOK_HORIZONS)


SENTENCE = "BTC又涨了，我有点慌，先买一点。"
READ_AS = {
    "extractor": {
        "valence": "positive", "arousal": "unstated", "expectation": "unstated", "intent": "buy", "reason": "unstated", "horizon": "unstated",
        "assets_mentioned": ["BTC"], "summary_en": "It rose again; buying a little.",
        "evidence": [{"field": "valence", "quote": "又涨了"}, {"field": "intent", "quote": "先买一点"}],
    },
    "checker": {"supported": True, "reason": "fine"},
}
CLEAN_EN = ("Your words read as a positive buy. Of 119 moments like it, 27 turned out right after 30 days (22.7%); "
            "of your usual buys, 376 of 844 did (44.5%). Verdict for buys: worse than your usual.")
CLEAN_ZH = "这句话被读成情绪正面、打算买入的时刻。像这样的买入有 119 笔，30 天后对了 27 笔（22.7%）；你平时的买入 844 笔里对了 376 笔（44.5%）。买入的结论：比平时差。"


def look_51d(monkeypatch, drafts: list[str], language: str = "en"):
    prompts: list[str] = []

    def chat_text(self, agent, system, user, temperature, seed=7):
        prompts.append(user)
        return drafts.pop(0) if len(drafts) > 1 else drafts[0]

    monkeypatch.setattr(LocalModel, "chat_json", lambda self, agent, system, user, schema, temperature, seed=7: READ_AS[agent])
    monkeypatch.setattr(LocalModel, "chat_text", chat_text)
    return run_look(SENTENCE, _table_51d(), language=language), prompts


def test_the_sheet_behind_51ds_case_has_thirty_days_only_and_says_worse():
    from ledger_mirror.schema import NoteFields

    look = build_look(NoteFields.model_validate(READ_AS["extractor"]), _table_51d())
    sheet = look.model_sheet()
    assert look.light.level == "worse" and (look.light.group_due, look.light.group_right, look.light.usual.due, look.light.usual.right) == (119, 27, 844, 376)
    assert "  30-day scores: 119 due, 27 turned out right (22.7%)" in sheet and "40" not in sheet
    assert "  7 days later: 119 due, 40 turned out right" in look.sheet()  # the 40 is a 7-day number: in the old sheet only


def test_51d_a_seven_day_count_said_of_the_similar_ones_is_stopped(monkeypatch):
    """51D I: "Of the 119 similar past moments, 40 turned out right" — 40 is not in the 30-day sheet."""
    said = "Of the 119 similar past moments, 40 turned out right. Verdict for buys: worse than your usual."
    result, prompts = look_51d(monkeypatch, [said])
    assert result.source == "template" and len(prompts) == 2
    assert "Your previous draft gave numbers that are not in the fact sheet (40)." in prompts[1]
    assert result.paragraph.endswith("Compared by the 30-day score with all your buys: worse than your usual.")


def test_51d_a_comparison_in_words_of_its_own_is_stopped(monkeypatch):
    said = "Your usual buys have a worse 30-day score. Verdict for buys: worse than your usual."
    result, prompts = look_51d(monkeypatch, [said])
    assert result.source == "template" and len(prompts) == 2
    assert "Your previous draft compared in words of its own (worse)." in prompts[1]


def test_a_chinese_comparison_in_words_of_its_own_is_stopped(monkeypatch):
    result, prompts = look_51d(monkeypatch, ["你平时的买入表现更差。买入的结论：比平时差。"], "zh-CN")
    assert result.source == "template" and len(prompts) == 2 and "(更差)" in prompts[1]
    assert result.paragraph.endswith("按 30 天成绩，和你所有的买入比：比平时差。")


@pytest.mark.parametrize("language, clean", [("en", CLEAN_EN), ("zh-CN", CLEAN_ZH)])
def test_a_clean_paragraph_passes_in_either_language(monkeypatch, language, clean):
    result, prompts = look_51d(monkeypatch, [clean], language)
    assert result.source == "model" and result.paragraph == clean and len(prompts) == 1


def test_a_paragraph_fixed_on_the_rewrite_is_kept(monkeypatch):
    result, prompts = look_51d(monkeypatch, ["Of the 119 similar past moments, 40 turned out right.", CLEAN_EN])
    assert result.source == "model" and result.paragraph == CLEAN_EN and len(prompts) == 2


# ---------------------------------------------------------------- the two guards on their own


def test_integer_guard_reads_whole_numbers_outside_percentages():
    from ledger_mirror.agents.summarizer import integer_problems

    sheet = "Similar past moments: 119.\n  30-day scores: 116 due, 27 turned out right (23.3%), mean score -1.8%.\nYour usual buys: 1314 with a 30-day score. On 2025-01-20."
    assert integer_problems("116 due, 27 right, 23.3%, -1.8%, 30 days, 1,314 in all, on 2025-01-20", sheet) == []
    assert integer_problems("40 turned out right", sheet) == ["40"]
    assert integer_problems("23 of them", sheet) == ["23"]  # 23 is only inside a percentage of the sheet
    assert integer_problems("a mean of -1.8 and 2.5", sheet) == ["2.5"]  # a decimal without a percent sign must be one of the sheet's
    assert integer_problems("七天里有三笔", sheet) == []  # numbers in words are not read


def test_comparison_guard_leaves_the_fixed_words_alone():
    from ledger_mirror.agents.summarizer import comparison_problems

    assert comparison_problems("Verdict for buys: Worse than your usual. 买入的结论：比平时好。Better than your usual.") == []
    assert comparison_problems("This went better; the sells did worse and beat nothing.") == ["beat", "better", "worse"]
    assert comparison_problems("upbeat, lowered, betterment") == []  # whole words only
    assert comparison_problems("这次低于平时，也不如上次，跑输了。") == ["不如", "低于", "跑输"]


def test_the_new_rules_are_in_both_instructions_and_the_old_ones_stay():
    from ledger_mirror.agents.summarizer import SYSTEM, WRITE_IN

    assert "Keep it to 2–3 sentences." in SYSTEM and "3–5" not in SYSTEM
    for rule in ("1. Use only the numbers and words in the fact sheet. Add nothing.", "2. Never tell the trader what to do.",
                 "4. If the fact sheet says there are no similar past moments, say so in one sentence.", "5. End without any closing advice or encouragement."):
        assert rule in SYSTEM
    assert "no opening line and no closing line" in SYSTEM and '"better", "worse", "higher", "lower", "outperform" or "beat"' in SYSTEM
    for words in ("只写 2～3 句", "用「你」", "不要写开头语", "「程序结束」", "不要用「更好」「更差」"):
        assert words in WRITE_IN["zh-CN"]
