"""The interface text tables and their guards. Offline, no Streamlit.

Three guards on the tables themselves: every listed language has exactly the
English keys; every key has the same placeholders in every language; English
carries no Chinese character and every other language actually translated
(except the few keys that are the same everywhere on purpose).
"""

from __future__ import annotations

import re
from pathlib import Path
from string import Formatter

import pytest

from ledger_mirror import i18n
from ledger_mirror.i18n import EN, LANGUAGES, SAME_IN_EVERY_LANGUAGE, TABLES, field_label, text, translator, value_label

HAN = re.compile(r"[一-鿿]")
LETTERS = re.compile(r"[A-Za-z]")


def placeholders(sentence: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(sentence) if name is not None}


# ---------------------------------------------------------------- the three table guards


def test_every_listed_language_has_exactly_the_english_keys():
    assert "en" in LANGUAGES and TABLES["en"] is EN
    for language in LANGUAGES:
        table = TABLES[language]
        missing = sorted(set(EN) - set(table))
        extra = sorted(set(table) - set(EN))
        assert not missing and not extra, f"{language}: missing {missing}; extra {extra}"


def test_every_key_has_the_same_placeholders_in_every_language():
    wrong = []
    for language in LANGUAGES:
        for key, sentence in TABLES[language].items():
            if key in EN and placeholders(sentence) != placeholders(EN[key]):
                wrong.append((language, key, sorted(placeholders(EN[key])), sorted(placeholders(sentence))))
    assert not wrong, f"placeholders differ from English: {wrong}"


def test_english_has_no_chinese_and_every_other_language_translated():
    assert len(SAME_IN_EVERY_LANGUAGE) <= 5 and set(SAME_IN_EVERY_LANGUAGE) <= set(EN)
    assert all(reason for reason in SAME_IN_EVERY_LANGUAGE.values())
    chinese_in_english = sorted(key for key, sentence in EN.items() if HAN.search(sentence))
    assert not chinese_in_english, f"Chinese characters in the English table: {chinese_in_english}"
    untranslated, changed_on_purpose, without_han = [], [], []
    for language in LANGUAGES:
        if language == "en":
            continue
        for key, sentence in TABLES[language].items():
            if key not in EN:
                continue
            if key in SAME_IN_EVERY_LANGUAGE:
                if sentence != EN[key]:
                    changed_on_purpose.append((language, key))
                continue
            if sentence == EN[key]:
                untranslated.append((language, key))
            # a value with no word in it (punctuation, a separator) has nothing to carry a Chinese character
            if language == "zh-CN" and LETTERS.search(EN[key]) and not HAN.search(sentence):
                without_han.append(key)
    assert not untranslated, f"same as English: {untranslated}"
    assert not changed_on_purpose, f"listed as the same in every language, but differs: {changed_on_purpose}"
    assert not without_han, f"zh-CN without a Chinese character: {without_han}"


# ---------------------------------------------------------------- text(), the lookup


def test_text_reads_english_formats_placeholders_and_rejects_unknown_keys():
    assert text("en", "nav.checkup") == "Check-up"
    assert text("en", "sidebar.foot.counts", decision_trades=51, with_words=43) == "51 decision trades · 43 with your own words."
    assert text("en", "table.score_days", n=7) == "7 d"
    with pytest.raises(KeyError):
        text("en", "nav.no_such_page")
    t = translator("en")
    assert t("look.button") == "Look" and t("facts.of_those.buy", n=3) == "Of those, 3 were buys."


def test_text_falls_back_to_english_and_records_the_gap(monkeypatch):
    monkeypatch.setitem(i18n.TABLES, "xx", {"nav.checkup": "Xx"})
    monkeypatch.setattr(i18n, "MISSING", set())
    assert text("xx", "nav.checkup") == "Xx"
    assert text("xx", "nav.mirror") == "Mirror"  # not in the xx table: English, and the gap is recorded
    assert i18n.MISSING == {("xx", "nav.mirror")}
    assert text("nope", "nav.mirror") == "Mirror"  # an unregistered language reads English


def test_field_and_value_labels_in_english_are_the_machine_values():
    assert field_label("en", "self_control") == "self-control" and field_label("en", "valence") == "valence"
    assert value_label("en", "valence", "positive") == "positive" and value_label("en", "reason", "cash_need") == "cash_need"
    assert value_label("en", "valence", None) == "—" and value_label("en", "valence", "silent") == "—"
    assert value_label("en", "valence", float("nan")) == "—"
    assert value_label("en", "valence", "something-new") == "something-new"  # an unknown machine value is shown as it is


# ---------------------------------------------------------------- the facts: counted first, worded per language


def _facts_table():
    """Six matches for valence=positive: four buys (one too recent), two sells; one silent row."""
    import math

    import pandas as pd

    from ledger_mirror.mirror import mirror_table
    from ledger_mirror.schema import NoteFields

    rows = [
        ("a", "2026-01-01", "buy", True, 0.05, 0.10, 0.20),
        ("b", "2026-02-01", "buy", True, -0.05, -0.10, math.nan),
        ("c", "2026-03-01", "buy", True, 0.02, 0.04, math.nan),
        ("d", "2026-04-01", "buy", True, math.nan, math.nan, math.nan),
        ("e", "2026-05-01", "sell", True, 0.01, 0.02, 0.03),
        ("f", "2026-06-01", "sell", True, -0.01, -0.02, -0.03),
        ("g", "2026-07-01", "buy", False, 0.0, 0.0, 0.0),
    ]
    scored = pd.DataFrame(
        [
            {"trade_id": i, "occurred_at": d, "asset_symbol": "BTC", "type": t, "has_words": w, "non_decision": False, "score_7d": s7, "score_30d": s30, "score_90d": s90}
            for i, d, t, w, s7, s30, s90 in rows
        ]
    )
    fields = {i: NoteFields.model_validate({"valence": "positive", "intent": "buy"}) for i, _, _, w, *_ in rows if w}
    return mirror_table(scored, fields, {})


def test_facts_hold_the_counts_and_the_english_lines_are_worded_from_them():
    from ledger_mirror.look import build_facts, fact_lines, template_summary
    from ledger_mirror.schema import NoteFields

    facts = build_facts(NoteFields.model_validate({"valence": "positive"}), _facts_table())
    assert facts.stated == {"valence": "positive"} and facts.matched_on == ["valence"] and facts.silent == 1
    assert set(facts.by_type) == {"buy", "sell"}
    buys, sells = facts.by_type["buy"], facts.by_type["sell"]
    assert (buys.n, buys.too_recent) == (4, 1) and set(buys.horizons) == {7, 30, 90}
    assert buys.horizons[7].due == 3 and buys.horizons[7].right == 2 and buys.horizons[90].due == 1
    assert (sells.n, sells.too_recent) == (2, 0) and sells.horizons[30].worst == -0.02 and sells.horizons[30].best == 0.02
    assert facts.lines == fact_lines(facts, "en") == fact_lines(facts)
    assert facts.lines[2] == "Of those, 4 were buys." and facts.lines[3] == "  1 of them are too recent to score at any horizon yet."
    assert facts.lines[4] == "  7 days later: 3 due, 2 turned out right, mean score +0.7%, worst -5.0%, best +5.0%."
    assert facts.lines[-1] == "For comparison, 1 of your trades carry no words at all."
    summary = template_summary(facts)
    assert summary.startswith("You have been here 6 times before, judging by what you wrote. 7 days later: 3 due")
    assert summary.count(" days later:") == 6 and summary.endswith("90 days later: 2 due, 1 turned out right, mean score +0.0%, worst -3.0%, best +3.0%.")


def test_template_without_a_due_horizon_keeps_the_old_shape():
    """Three matches, all too recent: the old code joined nothing after the head sentence and still appended a full stop."""
    import math

    import pandas as pd

    from ledger_mirror.look import build_facts, template_summary
    from ledger_mirror.mirror import mirror_table
    from ledger_mirror.schema import NoteFields

    scored = pd.DataFrame(
        [{"trade_id": i, "occurred_at": f"2026-0{i}-01", "asset_symbol": "BTC", "type": "buy", "has_words": True, "non_decision": False, "score_7d": math.nan, "score_30d": math.nan, "score_90d": math.nan} for i in (1, 2, 3)]
    )
    table = mirror_table(scored, {i: NoteFields.model_validate({"valence": "negative"}) for i in (1, 2, 3)}, {})
    facts = build_facts(NoteFields.model_validate({"valence": "negative"}), table)
    assert facts.by_type["buy"].horizons == {} and facts.by_type["buy"].too_recent == 3
    assert template_summary(facts) == "You have been here 3 times before, judging by what you wrote.."


def test_disclaimer_in_english_is_the_summarizer_constant():
    from ledger_mirror.agents.summarizer import DISCLAIMER, disclaimer

    assert disclaimer("en") == DISCLAIMER == text("en", "look.disclaimer") == disclaimer()


# ---------------------------------------------------------------- the Chinese pages: nothing missing, nothing leaking, the same numbers


@pytest.fixture
def demo(tmp_path, sample_backup, fake_store):
    from ledger_mirror.ui.data import load_demo
    from tests.conftest import SAMPLE, utc
    from tests.test_ui_data import write_fields

    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    return load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=utc(2026, 9, 19))


NUMBER = re.compile(r"[+-]?\d+(?:\.\d+)?%?")
# English that may stand inside a Chinese sentence: references are not translated (05A D-1c).
ENGLISH_ALLOWED_IN_CHINESE = ("Barber & Odean",)
# The status dot's hover text is the indicator's note from checkup.py — diagnostic English shared with the
# command line, which this batch does not touch (05A D-1d); it is not part of the visible page. Only that
# one span is exempt: a title attribute anywhere else is checked like any other text (05D S3).
TOOLTIP = re.compile(r'(<span) title="[^"]*"(><span class="lm-dot )')


def english_fragments(sentence: str, at_least: int = 12) -> list[str]:
    """The literal parts of an English value (between placeholders) that are long enough to be recognisable."""
    return [part for part in re.split(r"\{[^}]*\}", sentence) if len(part) >= at_least]


def test_every_field_and_every_enum_member_has_a_key():
    from ledger_mirror.schema import ALL_FIELDS, NoteFields

    missing = []
    for name in ALL_FIELDS:
        if f"field.{name}" not in EN:
            missing.append(f"field.{name}")
        for member in NoteFields.model_fields[name].annotation:
            if f"value.{name}.{member.value}" not in EN:
                missing.append(f"value.{name}.{member.value}")
    assert not missing, f"keys the table lacks for the fields' enums: {missing}"
    assert "zh-CN" in LANGUAGES  # the Chinese table is listed, so the key guard above covers it too


def test_chinese_pages_leak_no_english_sentence_and_fall_back_nowhere(demo, monkeypatch):
    from tests.test_english_golden import render_pages

    monkeypatch.setattr(i18n, "MISSING", set())
    rendered = TOOLTIP.sub(r"\1\2", "\n".join(body for _, body in render_pages(demo, "zh-CN")))
    leaks = []
    for key, sentence in EN.items():
        if key in SAME_IN_EVERY_LANGUAGE:
            continue
        for fragment in english_fragments(sentence):
            if fragment in rendered and fragment not in ENGLISH_ALLOWED_IN_CHINESE:
                leaks.append((key, fragment))
    assert not leaks, f"English sentences in the Chinese rendering: {leaks}"
    assert i18n.MISSING == set(), f"keys that fell back to English: {sorted(i18n.MISSING)}"
    assert "体检" in rendered and "处置效应" in rendered and "未到期" in rendered and "当时写的" in rendered


def test_chinese_and_english_renderings_carry_the_same_numbers(demo):
    from collections import Counter

    from tests.test_english_golden import render_pages

    english = dict(render_pages(demo, "en"))
    chinese = dict(render_pages(demo, "zh-CN"))
    assert list(english) == list(chinese)
    different = []
    for name in english:
        if Counter(NUMBER.findall(english[name])) != Counter(NUMBER.findall(chinese[name])):
            different.append((name, Counter(NUMBER.findall(english[name])) - Counter(NUMBER.findall(chinese[name])), Counter(NUMBER.findall(chinese[name])) - Counter(NUMBER.findall(english[name]))))
    assert not different, f"numbers differ between the languages: {different}"
    assert NUMBER.findall(english["facts.many"])  # the comparison is not vacuous: the sheet carries scores


def test_chinese_facts_and_template_use_the_chinese_words_and_the_same_numbers():
    from ledger_mirror.look import build_facts, fact_lines, template_summary
    from ledger_mirror.schema import NoteFields

    facts = build_facts(NoteFields.model_validate({"valence": "positive"}), _facts_table())
    lines = fact_lines(facts, "zh-CN")
    assert lines[0] == "你刚写的话，拆成格子：情绪好坏=正面" and lines[2] == "其中 4 笔是买入。"
    assert lines[4] == "  7 天后：3 笔到期，2 笔对了，平均成绩 +0.7%，最低 -5.0%，最高 +5.0%。"
    assert NUMBER.findall("\n".join(lines)) == NUMBER.findall(facts.sheet())
    summary = template_summary(facts, "zh-CN")
    assert summary.startswith("照你写的话看，你以前来过这里 6 次；7 天后：3 笔到期") and summary.endswith("最高 +3.0%。")
    assert NUMBER.findall(summary) == NUMBER.findall(template_summary(facts))
    none = build_facts(NoteFields.model_validate({"valence": "negative"}), _facts_table())
    assert none.matched.empty and template_summary(none, "zh-CN") == "你的记录里还没有读起来像这一刻的时刻，所以暂时没有可以比较的。"
    assert fact_lines(none, "zh-CN") == ["你刚写的话，拆成格子：情绪好坏=负面", "过去的相似时刻：你的记录里没有找到。"]


def test_nothing_the_program_writes_trips_the_advice_guard():
    """The guard that rejects a model paragraph must never reject the program's own words: no table value
    but the disclaimer (whose point is the word "advice" / "建议") may match FORBIDDEN, and neither the fact
    lines nor the fallback template may, in any language (05D P1: "最好" for best did)."""
    from ledger_mirror.agents.summarizer import violates
    from ledger_mirror.look import build_facts, fact_lines, look_template, template_summary, verdict_lines
    from ledger_mirror.schema import NoteFields
    from tests.test_verdict import looks_at_every_level

    for language in LANGUAGES:
        hits = {key: violates(value) for key, value in TABLES[language].items() if violates(value)}
        assert set(hits) == {"look.disclaimer"}, f"{language}: table values that would be rejected as advice: {hits}"
        for spec in ({"valence": "positive"}, {"valence": "positive", "arousal": "calm"}, {"valence": "negative"}):
            facts = build_facts(NoteFields.model_validate(spec), _facts_table())
            assert violates("\n".join(fact_lines(facts, language))) == [], (language, spec)
            assert violates(template_summary(facts, language)) == [], (language, spec)
        # the light's lines and the template with the light's sentence after it (52B S-2), at every level
        for look in looks_at_every_level():
            assert violates("\n".join(verdict_lines(look, language))) == [], (language, look.light.level)
            assert violates(look_template(look, language)) == [], (language, look.light.level)


def test_the_light_in_chinese_carries_the_same_numbers_and_no_english_sentence(monkeypatch):
    """The new lines and the template's new sentence (52B S-2) under the same two guards as the pages."""
    from collections import Counter

    from ledger_mirror.look import look_template, verdict_lines
    from tests.test_verdict import looks_at_every_level

    monkeypatch.setattr(i18n, "MISSING", set())
    for look in looks_at_every_level():
        english = "\n".join(verdict_lines(look)) + "\n" + look_template(look)
        chinese = "\n".join(verdict_lines(look, "zh-CN")) + "\n" + look_template(look, "zh-CN")
        assert Counter(NUMBER.findall(english)) == Counter(NUMBER.findall(chinese)), look.light.level
        leaks = [(key, fragment) for key, sentence in EN.items() if key not in SAME_IN_EVERY_LANGUAGE for fragment in english_fragments(sentence) if fragment in chinese]
        assert not leaks, f"English in the Chinese light lines: {leaks}"
        assert HAN.search(chinese) and text("zh-CN", f"verdict.level.{look.light.level}") in chinese
    assert i18n.MISSING == set()


# ---------------------------------------------------------------- no user-visible English literal outside the table


UI_FILES = ("pages.py", "components.py", "charts.py", "app.py", "data.py", "kline.py", "state.py", "chartlib.py")
WORDS = re.compile(r"[A-Za-z]{2,}\s+[A-Za-z]{2,}")  # two words: a sentence, not a name
KEY_SHAPED = re.compile(r"^[a-z0-9_]+(\.[A-Za-z0-9_]+)+$")
HTML_TAG = re.compile(r"</?[a-z]+[\s>/]")  # a piece of markup, even when it does not start with "<"
MARKUP = ("lm-", "data-testid", "st-key", "{{")
# Literals that may stay in ui/ — each one with the reason it is not a sentence the pages show. Keep this list short.
ALLOWED_LITERALS: dict[str, str] = {
    "small sample": "data.STATUS_SMALL, a machine value matched against checkup.py's note; the page shows status.small",
    "not computable": "data.STATUS_NONE, a machine value; the page shows status.none",
    "with words": "the label mirror.silence_statistics puts in its `spoke` column; a machine value the counts are read by",
    "note: no extracted fields at ": "the command line's note when `extract` has not run; printed by `mirror` and `look`, never by a page",
    "; run `extract` first for the fields to appear": "the second half of that note",
    "forbidden column ": "an assertion message for developers",
    "ledger-mirror ui": "argparse's program name, seen only on the command line",
}


def ui_literals(name: str) -> list[tuple[int, str]]:
    """Every string constant (and every constant part of an f-string) in the file, docstrings left out."""
    import ast

    from ledger_mirror import ui

    tree = ast.parse((Path(ui.__file__).parent / name).read_text(encoding="utf-8"))
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                docstrings.add(id(first.value))
    return [
        (node.lineno, node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings
    ]


def looks_like_a_sentence(literal: str) -> bool:
    if literal.startswith("<") or literal.startswith("-") or KEY_SHAPED.match(literal) or any(mark in literal for mark in MARKUP):
        return False
    if HTML_TAG.search(literal):
        return False
    return bool(WORDS.search(literal) or HAN.search(literal))


def test_no_user_visible_english_literal_lives_outside_the_table():
    offenders, seen = [], set()
    for name in UI_FILES:
        for line, literal in ui_literals(name):
            if not looks_like_a_sentence(literal):
                continue
            if literal in ALLOWED_LITERALS:
                seen.add(literal)
            else:
                offenders.append(f"{name}:{line}: {literal!r}")
    assert not offenders, "sentences outside the i18n table:\n" + "\n".join(offenders)
    assert len(ALLOWED_LITERALS) <= 10
    assert seen == set(ALLOWED_LITERALS), f"allowed literals no longer in ui/: {set(ALLOWED_LITERALS) - seen}"


# ---------------------------------------------------------------- page 3 in Chinese: the model is asked to write Chinese, the guard still applies


CHINESE_FIELDS = {
    "extractor": {
        "valence": "positive", "arousal": "activated", "expectation": "unstated", "intent": "buy", "reason": "gut", "horizon": "unstated",
        "assets_mentioned": [], "summary_en": "It rose again; afraid of missing out, I am buying a little.",
        "evidence": [{"field": "valence", "quote": "怕错过"}, {"field": "arousal", "quote": "追一点"}, {"field": "intent", "quote": "追一点"}, {"field": "reason", "quote": "怕错过"}],
    },
    "checker": {"supported": True, "reason": "fine"},
}


def _look_in_chinese(demo, monkeypatch, drafts: list[str]):
    from ledger_mirror.agents.client import LocalModel
    from ledger_mirror.ui.data import run_look

    prompts: list[str] = []

    def chat_text(self, agent, system, user, temperature, seed=7):
        prompts.append(user)
        return drafts.pop(0) if len(drafts) > 1 else drafts[0]

    monkeypatch.setattr(LocalModel, "chat_json", lambda self, agent, system, user, schema, temperature, seed=7: CHINESE_FIELDS[agent])
    monkeypatch.setattr(LocalModel, "chat_text", chat_text)
    return run_look("又涨了，怕错过，追一点。", demo.table, language="zh-CN"), prompts


def test_chinese_look_asks_for_chinese_and_keeps_the_model_paragraph(demo, monkeypatch):
    from ledger_mirror.agents.summarizer import DISCLAIMER, WRITE_IN, violates
    from ledger_mirror.ui.data import LookResult

    result, prompts = _look_in_chinese(demo, monkeypatch, ["照你写的话看，这样的时刻你来过三次。那三次都没有对。"])
    assert isinstance(result, LookResult) and result.source == "model"
    assert result.paragraph == "照你写的话看，这样的时刻你来过三次。那三次都没有对。"
    assert result.disclaimer == text("zh-CN", "look.disclaimer") == "这只是你自己过去记录的汇总，不是投资建议。"
    assert result.fact_lines[0] == "你刚写的话，拆成格子：情绪好坏=正面、情绪强弱=激动、打算=买入、理由=直觉"
    assert violates(result.paragraph) == [] and DISCLAIMER not in result.paragraph
    assert len(prompts) == 1 and prompts[0].endswith(WRITE_IN["zh-CN"]) and prompts[0].startswith("Fact sheet:\nWhat you wrote just now, in fields:")


def test_chinese_look_falls_back_to_the_chinese_template_when_the_model_advises(demo, monkeypatch):
    from ledger_mirror.ui.data import LookResult

    result, prompts = _look_in_chinese(demo, monkeypatch, ["建议这次别追。", "这次还是建议等等。"])
    assert isinstance(result, LookResult) and result.source == "template" and len(prompts) == 2
    assert result.paragraph.startswith("照你写的话看，你以前来过这里 3 次；7 天后：3 笔到期")
    assert result.disclaimer == "这只是你自己过去记录的汇总，不是投资建议。"
    assert "建议" not in result.paragraph


def test_english_look_prompt_carries_no_extra_instruction(demo, monkeypatch):
    from ledger_mirror.agents.client import LocalModel
    from ledger_mirror.ui.data import run_look

    prompts: list[str] = []
    monkeypatch.setattr(LocalModel, "chat_json", lambda self, agent, system, user, schema, temperature, seed=7: CHINESE_FIELDS[agent])
    monkeypatch.setattr(LocalModel, "chat_text", lambda self, agent, system, user, temperature, seed=7: prompts.append(user) or "You have been here before.")
    result = run_look("又涨了，怕错过，追一点。", demo.table)
    assert result.source == "model" and prompts[0].endswith("\n\nWrite the mirror.") and "简体中文" not in prompts[0]
