"""The two keyword fields: certainty and self_control."""

from __future__ import annotations

import pytest

from ledger_mirror.keywords import apply_keywords, certainty, self_control
from ledger_mirror.schema import NoteFields


@pytest.mark.parametrize(
    "text, expected",
    [
        ("这次一定要拿回来", ("strong", "一定")),
        ("肯定会涨，稳了", ("strong", "肯定会")),
        ("不一定涨，先看看", ("weak", "不一定")),
        ("不确定，试试看", ("weak", "不确定")),
        ("也许能反弹", ("weak", "也许")),
        ("I must add here", ("strong", "must")),
        ("I bought mustard, not sure why", ("weak", "not sure")),
        ("Definitely the bottom, maybe", ("strong", "Definitely")),
        ("It could bounce, I think", ("weak", "could")),
        ("按计划定投", ("unstated", None)),
        ("Obviously not necessarily a top", ("strong", "Obviously")),
    ],
)
def test_certainty(text, expected):
    assert certainty(text) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("涨疯了，忍不住追了一点", ("gave_in", "忍不住")),
        ("没忍住又买了", ("gave_in", "没忍住")),
        ("本来想全卖，忍住了，只卖了一点", ("restrained", "忍住了")),
        ("忍住没买", ("restrained", "忍住没买")),
        ("想了想还是买了", ("unstated", None)),
        ("算了，还是买了", ("unstated", None)),
        ("还是买了，没管住手", ("gave_in", "还是买了")),
        ("手痒，又追了", ("gave_in", "手痒")),
        ("I held back this time", ("restrained", "held back")),
        ("couldn't resist, gave in", ("gave_in", "couldn't resist")),
        ("忍住了，但后来没忍住", ("gave_in", "没忍住")),
        ("按计划定投", ("unstated", None)),
    ],
)
def test_self_control(text, expected):
    assert self_control(text) == expected


def test_apply_keywords_writes_evidence_and_leaves_model_fields_alone():
    fields = NoteFields.model_validate({"intent": "buy", "evidence": [{"field": "intent", "quote": "追了"}]})
    note = "涨疯了，肯定还能涨，忍不住追了一点。"
    filled = apply_keywords(fields, note)
    assert filled.certainty.value == "strong" and filled.evidence_for("certainty") == "肯定"
    assert filled.self_control.value == "gave_in" and filled.evidence_for("self_control") == "忍不住"
    assert filled.intent.value == "buy" and filled.evidence_for("intent") == "追了"
    assert filled.stated_fields() == ["intent"]  # keyword fields are never "stated" for the checker
    quiet = apply_keywords(fields, "按计划定投。")
    assert quiet.certainty.value == "unstated" and quiet.evidence_for("certainty") is None
