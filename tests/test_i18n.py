"""The interface text tables and their guards. Offline, no Streamlit.

Three guards on the tables themselves: every listed language has exactly the
English keys; every key has the same placeholders in every language; English
carries no Chinese character and every other language actually translated
(except the few keys that are the same everywhere on purpose).
"""

from __future__ import annotations

import re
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
