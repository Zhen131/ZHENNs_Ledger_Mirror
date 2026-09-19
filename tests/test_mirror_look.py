import math

import pandas as pd

from ledger_mirror.agents.summarizer import DISCLAIMER, violates
from ledger_mirror.look import build_facts, find_similar, template_summary
from ledger_mirror.mirror import group_scores, mirror_table, silence_statistics
from ledger_mirror.schema import NoteFields


def _scored():
    return pd.DataFrame(
        [
            {"trade_id": "a", "occurred_at": "2026-01-01", "asset_symbol": "BTC", "type": "buy", "has_raw_text": True, "score_7d": 0.05, "score_30d": 0.10, "score_90d": 0.20},
            {"trade_id": "b", "occurred_at": "2026-02-01", "asset_symbol": "BTC", "type": "buy", "has_raw_text": True, "score_7d": -0.05, "score_30d": -0.10, "score_90d": math.nan},
            {"trade_id": "c", "occurred_at": "2026-03-01", "asset_symbol": "ETH", "type": "sell", "has_raw_text": False, "score_7d": 0.01, "score_30d": 0.02, "score_90d": 0.03},
            {"trade_id": "d", "occurred_at": "2026-04-01", "asset_symbol": "ETH", "type": "buy", "has_raw_text": True, "score_7d": 0.02, "score_30d": 0.04, "score_90d": math.nan},
        ]
    )


def _fields():
    return {
        "a": NoteFields.model_validate({"valence": "positive", "arousal": "activated", "intent": "buy", "reason": "gut"}),
        "b": NoteFields.model_validate({"valence": "positive", "arousal": "calm", "intent": "buy"}),
        "d": NoteFields.model_validate({"valence": "neutral", "intent": "buy", "reason": "plan"}),
    }


def test_mirror_table_marks_silent_trades():
    table = mirror_table(_scored(), _fields())
    assert table.loc[table["trade_id"] == "c", "valence"].iloc[0] == "silent"
    assert table.loc[table["trade_id"] == "a", "valence"].iloc[0] == "positive"
    assert set(table.columns) >= {"score_7d", "score_30d", "score_90d", "certainty", "self_control"}


def test_group_scores_and_silence():
    table = mirror_table(_scored(), _fields())
    positive = group_scores(table, "valence", 30, min_count=2)
    assert list(positive["valence"]) == ["positive"]  # neutral has n=1 and is filtered out
    assert positive["trades"].iloc[0] == 2 and positive["hit_rate"].iloc[0] == 0.5
    silence = silence_statistics(table, 30)
    assert set(silence["spoke"]) == {"with note", "silent"}


def test_find_similar_relaxes_until_something_matches():
    table = mirror_table(_scored(), _fields())
    now = NoteFields.model_validate({"valence": "positive", "arousal": "activated"})
    hits, on = find_similar(now, table)
    assert list(hits["trade_id"]) == ["a"] and on == ["valence", "arousal"]
    now = NoteFields.model_validate({"valence": "positive", "intent": "sell"})
    hits, on = find_similar(now, table)
    assert set(hits["trade_id"]) == {"a", "b"} and on == ["valence"]
    nothing = NoteFields.model_validate({"valence": "negative"})
    hits, on = find_similar(nothing, table)
    assert hits.empty and on == []


def test_facts_are_counts_only_and_template_has_no_advice():
    table = mirror_table(_scored(), _fields())
    now = NoteFields.model_validate({"valence": "positive"})
    facts = build_facts(now, table)
    sheet = facts.sheet()
    assert "Similar past moments: 2" in sheet and "30 days later: 2 due" in sheet
    assert "BTC" not in sheet  # no asset names, no amounts
    summary = template_summary(facts)
    assert violates(summary) == []
    assert violates("You should buy the dip now") == ["you should"]
    assert violates("Last time you bought after a surge.") == []
    assert DISCLAIMER.endswith("not investment advice.")


def test_guard_catches_chinese_advice_too():
    assert violates("过去三次你都亏了，建议这次别买。") == ["建议"]
    assert violates("过去三次你都亏了。") == []
