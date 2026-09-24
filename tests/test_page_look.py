"""Page 3's minimum display (52B S-6): the main light on top, the diary's card under the facts.
The HTML pieces are built without Streamlit; ``pages.page_look`` hands them to ``st.html`` in this order."""

from __future__ import annotations

import re
from collections import Counter

import pytest

from ledger_mirror import i18n
from ledger_mirror.i18n import EN, SAME_IN_EVERY_LANGUAGE, text
from ledger_mirror.ui import components
from ledger_mirror.ui.data import load_demo, run_look
from tests.conftest import SAMPLE
from tests.test_journal import JOURNAL, JOURNAL_FIELDS
from tests.test_no_journal_golden import DRAFTS, FIXED_NOW, GOLDEN, NOTE, script
from tests.test_no_journal_golden import expected_now
from tests.test_ui_data import write_fields

LEVELS = ("worse", "better", "no_difference", "too_few")


@pytest.fixture
def demo(tmp_path, sample_backup, fake_store):
    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    return load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=FIXED_NOW, journal=JOURNAL, journal_fields=JOURNAL_FIELDS)


def result_for(demo, monkeypatch, language: str, case: str, diary: bool):
    script(monkeypatch, DRAFTS[case])
    result = run_look(NOTE, demo.table, language=language, journal=demo.journal if diary else None)
    result.seconds = 42.0  # the byline's only number that is not the data's
    return result


def golden_sections() -> dict[str, str]:
    parts = re.split(r"^### (.+)$", GOLDEN.read_text(encoding="utf-8"), flags=re.M)[1:]
    return {name: body[1:-1] for name, body in zip(parts[::2], parts[1::2])}


# ---------------------------------------------------------------- without a diary: the old three cards, the main light above them


@pytest.mark.parametrize("language", ["en", "zh-CN"])
@pytest.mark.parametrize("case", list(DRAFTS))
def test_without_a_diary_the_page_is_the_old_cards_with_the_light_on_top(demo, monkeypatch, language, case):
    pieces = components.look_result_html(result_for(demo, monkeypatch, language, case, diary=False), language)
    golden = golden_sections()
    assert len(pieces) == 4 and pieces[0].startswith('<div class="lm-card lm-light-card"><div class="lm-light ')
    assert pieces[1:] == [expected_now(f"page.{language}.{case}.{part}", golden[f"page.{language}.{case}.{part}"]) for part in ("fields", "facts", "paragraph")]
    assert not any(text(language, "journal.title") in piece for piece in pieces)


# ---------------------------------------------------------------- with a diary: its own card, under the facts, with its own light


@pytest.mark.parametrize("language", ["en", "zh-CN"])
def test_with_a_diary_its_card_sits_under_the_facts_with_its_own_light(demo, monkeypatch, language):
    result = result_for(demo, monkeypatch, language, "clean", diary=True)
    pieces = components.look_result_html(result, language)
    assert len(pieces) == 5
    light, fields, facts, diary, paragraph = pieces
    assert text(language, "look.fields.title") in fields and text(language, "look.facts.title") in facts and "lm-accent-card" in paragraph
    assert diary.startswith(f'<div class="lm-card"><p class="lm-card-title">{text(language, "journal.title")}</p>')
    assert '<div class="lm-light ' in diary and text(language, f"verdict.level.{result.journal_light.level}") in diary
    assert result.journal_lines[0] in diary.replace("&#x27;", "'") and result.journal_lines[0] not in facts
    kind = text(language, f"journal.kind.{result.journal_light.kind}")
    assert text(language, "journal.light.meta", kind=kind, days=result.journal_light.days) in diary


# ---------------------------------------------------------------- the badge: colour by level, and the words always there


@pytest.mark.parametrize("language", ["en", "zh-CN"])
@pytest.mark.parametrize("level", LEVELS)
def test_the_badge_carries_the_levels_words_and_its_colour_class(level, language):
    badge = components.light_badge(level, "sell", 120, "look", language)
    klass = {"worse": "lm-light-worse", "better": "lm-light-better"}.get(level, "lm-light-neutral")
    assert badge.startswith(f'<div class="lm-light {klass}"><span class="lm-light-dot"></span>')
    assert f'<span class="lm-light-level">{text(language, f"verdict.level.{level}")}</span>' in badge
    assert "120" in badge and text(language, "verdict.kind.sell") in badge


def test_the_colours_are_the_themes_warm_red_green_and_grey():
    from ledger_mirror.ui import theme

    assert f".lm-light-worse .lm-light-dot {{ background: {theme.DANGER}; }}" in theme.CSS
    assert f".lm-light-better .lm-light-dot {{ background: {theme.SUCCESS}; }}" in theme.CSS
    assert f"background: {theme.MUTED}; flex: none;" in theme.CSS  # every other level: grey


# ---------------------------------------------------------------- the language guards on the new page pieces


def test_page_three_in_chinese_leaks_no_english_and_carries_the_same_numbers(demo, monkeypatch):
    monkeypatch.setattr(i18n, "MISSING", set())
    number = re.compile(r"[+-]?\d+(?:\.\d+)?%?")
    english = components.look_result_html(result_for(demo, monkeypatch, "en", "template", diary=True), "en")
    chinese = components.look_result_html(result_for(demo, monkeypatch, "zh-CN", "template", diary=True), "zh-CN")
    assert len(english) == len(chinese) == 5
    for en, zh in zip(english, chinese):
        assert Counter(number.findall(en)) == Counter(number.findall(zh))
    rendered = "\n".join(chinese)
    leaks = [(key, part) for key, sentence in EN.items() if key not in SAME_IN_EVERY_LANGUAGE
             for part in re.split(r"\{[^}]*\}", sentence) if len(part) >= 12 and part in rendered]
    assert not leaks, leaks
    assert i18n.MISSING == set() and "只写没下单的日记" in rendered and "看 30 天" in rendered
