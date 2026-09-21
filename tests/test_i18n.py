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
