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
        "  7-day scores: 20 due, 0 turned out right, mean score -5.0%.",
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
    assert "  120 天后：20 笔到期，20 笔对了，平均成绩 +5.0%。" in model_lines(look, "zh-CN")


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
    assert "  30-day scores: 3 due, 0 turned out right, mean score -939.7%." in sheet
    assert "  7 days later: 3 due, 0 turned out right" in out and "worst -2426.1%" in out  # what `look` prints is the old sheet
    assert "Mirror (model):\nYou have been here 3 times before" in out
