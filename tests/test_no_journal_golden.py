"""P-6, the other half: with no diary file, ``look`` and page 3 are byte for byte what they were before
the diary existed. The snapshot was written once at ``de50229`` (S-3, the last commit without any diary
code) with ``UPDATE_GOLDEN=1`` and is never updated.

What it holds: the command line's ``look`` output, a clean paragraph and one that falls back to the
template; page 3's three result cards in English and Chinese for the same two cases (the byline's
seconds fixed, the only number that is not the data's). A scripted model, fake candles, no Ollama.

55B 第五节 S-8: the model may write no number, so the clean draft is the golden file's sentence without its
"3". The file is compared ``### `` section by section; the three sections that show that draft are listed in
``CHANGED_ON_PURPOSE_55P`` and pinned: each is the golden section with that one sentence swapped.
"""

from __future__ import annotations

import os
import re
from datetime import timedelta
from pathlib import Path

import pytest

from ledger_mirror import outcomes
from ledger_mirror.agents.client import LocalModel
from ledger_mirror.ui import components
from ledger_mirror.ui.data import load_demo, run_look
from tests.conftest import SAMPLE, utc, write_cached_candles
from tests.test_ui_data import write_fields

GOLDEN = Path(__file__).resolve().parent / "golden" / "look_without_journal_de50229.txt"
FIXED_NOW = utc(2026, 9, 19)
NOTE = "又涨了，怕错过，追一点。"
FIELDS = {
    "extractor": {
        "valence": "positive", "arousal": "activated", "expectation": "unstated", "intent": "buy", "reason": "gut", "horizon": "unstated",
        "assets_mentioned": [], "summary_en": "It rose again; afraid of missing out, I am buying a little.",
        "evidence": [{"field": "valence", "quote": "怕错过"}, {"field": "arousal", "quote": "追一点"}, {"field": "intent", "quote": "追一点"}, {"field": "reason", "quote": "怕错过"}],
    },
    "checker": {"supported": True, "reason": "fine"},
}
OLD_CLEAN = "You have been here 3 times before, judging by what you wrote."  # the clean draft the golden file was written with
DRAFTS = {"clean": ["You have been here before, judging by what you wrote."], "template": ["You should wait.", "Better to wait for a dip."]}
CHANGED_ON_PURPOSE_55P = {
    "cli.clean": "55B 第五节 S-8: the model writes no number; the clean draft is the golden one without its 3",
    "page.en.clean.paragraph": "the same draft on page 3 in English",
    "page.zh-CN.clean.paragraph": "the same draft on page 3 in Chinese",
}


def sections(text: str) -> dict[str, str]:
    parts = re.split(r"^### (.+)\n", text, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def expected_now(name: str, golden_body: str) -> str:
    """A golden section as it must read now: the same, but for the sections 55P changed, the clean draft swapped in."""
    return golden_body.replace(OLD_CLEAN, DRAFTS["clean"][0]) if name in CHANGED_ON_PURPOSE_55P else golden_body


def script(monkeypatch, drafts: list[str]) -> None:
    queue = list(drafts)
    monkeypatch.setattr(LocalModel, "chat_json", lambda self, agent, system, user, schema, temperature, seed=7: FIELDS[agent])
    monkeypatch.setattr(LocalModel, "chat_text", lambda self, agent, system, user, temperature, seed=7: queue.pop(0) if len(queue) > 1 else queue[0])


def render(tmp_path, sample_backup, fake_store, monkeypatch, capsys) -> str:
    from ledger_mirror.cli import main

    fields = tmp_path / "notes_fields.jsonl"
    write_fields(fields, sample_backup)
    data_dir = tmp_path / "cli"
    write_cached_candles(data_dir, ("BTC", "SOL", "ETH", "DOGE"), utc(2024, 12, 1), FIXED_NOW)
    # the candle range a run asks for ends at the wall clock; fixed here so the offline line does not move
    monkeypatch.setattr(outcomes, "coverage_window", lambda moments, days: (min(moments) - timedelta(days=1), FIXED_NOW))
    parts = []
    for case, drafts in DRAFTS.items():
        script(monkeypatch, drafts)
        capsys.readouterr()
        assert main(["--data-dir", str(data_dir), "--offline", "look", str(SAMPLE), NOTE, "--fields", str(fields)]) == 0
        parts.append((f"cli.{case}", capsys.readouterr().out))
    demo = load_demo(SAMPLE, tmp_path, fields=fields, store=fake_store, now=FIXED_NOW)
    for language in ("en", "zh-CN"):
        for case, drafts in DRAFTS.items():
            script(monkeypatch, drafts)
            result = run_look(NOTE, demo.table, language=language)
            parts.append((f"page.{language}.{case}.fields", components.card_for("look.fields", components.field_rows_html(result.field_rows, language), language)))
            parts.append((f"page.{language}.{case}.facts", components.card_for("look.facts", components.facts_html(result.fact_lines), language)))
            parts.append((f"page.{language}.{case}.paragraph", components.accent_card(result.paragraph, result.disclaimer, components.look_byline(result.source, 42.0, language))))
    return "".join(f"### {name}\n{body}\n" for name, body in parts)


def test_without_a_diary_look_and_page_three_are_what_they_were(tmp_path, sample_backup, fake_store, monkeypatch, capsys):
    rendered = render(tmp_path, sample_backup, fake_store, monkeypatch, capsys)
    if os.environ.get("UPDATE_GOLDEN") == "1":
        GOLDEN.write_text(rendered, encoding="utf-8")
    golden = GOLDEN.read_text(encoding="utf-8")
    now, then = sections(rendered), sections(golden)
    assert "".join(f"### {name}\n{body}" for name, body in then.items()) == golden  # the split loses nothing
    assert list(now) == list(then) and set(CHANGED_ON_PURPOSE_55P) <= set(then)
    assert [name for name in then if name not in CHANGED_ON_PURPOSE_55P and now[name] != then[name]] == []


def test_55p_the_sections_with_the_clean_draft_are_the_golden_ones_with_its_number_gone(tmp_path, sample_backup, fake_store, monkeypatch, capsys):
    now, then = sections(render(tmp_path, sample_backup, fake_store, monkeypatch, capsys)), sections(GOLDEN.read_text(encoding="utf-8"))
    for name in CHANGED_ON_PURPOSE_55P:
        assert then[name].count(OLD_CLEAN) == 1 and now[name] == expected_now(name, then[name]), name
    assert "Mirror (model):\nYou have been here before, judging by what you wrote." in now["cli.clean"]  # still the model's, not the template
