import math

import pandas as pd

from ledger_mirror.agents.summarizer import DISCLAIMER, violates
from ledger_mirror.look import build_facts, find_similar, template_summary
from ledger_mirror.mirror import chart_quadrants, chart_timeline, group_scores, mirror_table, quadrant_groups, silence_statistics
from ledger_mirror.schema import NoteFields


def _scored():
    return pd.DataFrame(
        [
            {"trade_id": "a", "occurred_at": "2026-01-01", "asset_symbol": "BTC", "type": "buy", "has_words": True, "non_decision": False, "score_7d": 0.05, "score_30d": 0.10, "score_90d": 0.20},
            {"trade_id": "b", "occurred_at": "2026-02-01", "asset_symbol": "BTC", "type": "buy", "has_words": True, "non_decision": False, "score_7d": -0.05, "score_30d": -0.10, "score_90d": math.nan},
            {"trade_id": "c", "occurred_at": "2026-03-01", "asset_symbol": "ETH", "type": "sell", "has_words": False, "non_decision": False, "score_7d": 0.01, "score_30d": 0.02, "score_90d": 0.03},
            {"trade_id": "d", "occurred_at": "2026-04-01", "asset_symbol": "ETH", "type": "buy", "has_words": True, "non_decision": False, "score_7d": 0.02, "score_30d": 0.04, "score_90d": math.nan},
            {"trade_id": "e", "occurred_at": "2026-05-01", "asset_symbol": "ETH", "type": "buy", "has_words": False, "non_decision": False, "score_7d": 0.02, "score_30d": 0.06, "score_90d": math.nan},
            {"trade_id": "task", "occurred_at": "2026-05-02", "asset_symbol": "XYZ", "type": "buy", "has_words": True, "non_decision": True, "score_7d": 0.0, "score_30d": 0.0, "score_90d": 0.0},
        ]
    )


def _fields():
    return {
        "a": NoteFields.model_validate({"valence": "positive", "arousal": "activated", "intent": "buy", "reason": "gut"}),
        "b": NoteFields.model_validate({"valence": "positive", "arousal": "calm", "intent": "buy"}),
        "d": NoteFields.model_validate({"valence": "neutral", "intent": "buy", "reason": "plan"}),
        "e": NoteFields.model_validate({"valence": "positive", "arousal": "activated", "intent": "buy"}),
        "task": NoteFields.model_validate({"valence": "positive", "arousal": "activated", "intent": "buy"}),
    }


def _notes():
    return {"e": {"text": "回忆补写", "source": "recalled"}}


def test_mirror_table_sources_and_non_decisions():
    table = mirror_table(_scored(), _fields(), _notes())
    assert "task" not in set(table["trade_id"])  # non-decision rows never enter the table
    by_id = table.set_index("trade_id")
    assert by_id.loc["a", "source"] == "at_the_time" and by_id.loc["c", "source"] == "silent"
    assert by_id.loc["e", "source"] == "recalled"  # words came from the recall sheet
    assert by_id.loc["c", "valence"] == "silent" and by_id.loc["a", "valence"] == "positive"
    assert set(table.columns) >= {"source", "score_7d", "score_30d", "score_90d", "certainty", "self_control"}


def test_group_scores_and_silence():
    table = mirror_table(_scored(), _fields(), _notes())
    positive = group_scores(table, "valence", 30, min_count=2)
    assert list(positive["valence"]) == ["positive"]  # neutral (n=1) and silent (n=1) are filtered out
    assert positive["trades"].iloc[0] == 3
    silence = silence_statistics(table, 30)
    assert set(silence["spoke"]) == {"with words", "silent"}


def test_quadrants_hollow_below_three(tmp_path):
    table = mirror_table(_scored(), _fields(), _notes())
    groups, excluded = quadrant_groups(table)
    by_key = {(g["valence"], g["arousal"]): g for g in groups}
    assert by_key[("positive", "activated")]["n"] == 2 and by_key[("positive", "activated")]["hollow"]
    assert by_key[("positive", "calm")]["n"] == 1 and by_key[("negative", "calm")]["n"] == 0
    assert excluded == 1  # d is neutral
    assert chart_quadrants(table, tmp_path / "q.png").exists()
    assert chart_timeline(table, tmp_path / "t.png").exists()


def test_find_similar_relaxes_until_something_matches_and_skips_silent():
    table = mirror_table(_scored(), _fields(), _notes())
    now = NoteFields.model_validate({"valence": "positive", "arousal": "calm"})
    hits, on = find_similar(now, table)
    assert list(hits["trade_id"]) == ["b"] and on == ["valence", "arousal"]
    now = NoteFields.model_validate({"valence": "positive", "intent": "sell"})
    hits, on = find_similar(now, table)
    assert set(hits["trade_id"]) == {"a", "b", "e"} and on == ["valence"]
    nothing = NoteFields.model_validate({"valence": "negative"})
    hits, on = find_similar(nothing, table)
    assert hits.empty and on == []


def test_facts_give_averages_from_three_matches_and_dates_only_below():
    table = mirror_table(_scored(), _fields(), _notes())
    three = build_facts(NoteFields.model_validate({"valence": "positive"}), table)
    sheet = three.sheet()
    assert "Similar past moments: 3" in sheet and "30 days later: 3 due" in sheet
    assert "BTC" not in sheet  # no asset names, no amounts
    assert violates(template_summary(three)) == []
    one = build_facts(NoteFields.model_validate({"valence": "positive", "arousal": "calm"}), table)
    sheet = one.sheet()
    assert "Similar past moments: 1" in sheet and "2026-02-01" in sheet and "mean score" not in sheet
    summary = template_summary(one)
    assert "once" in summary and "2026-02-01" in summary and "mean" not in summary
    assert violates("You should buy the dip now") == ["you should"]
    assert violates("Last time you bought after a surge.") == []
    assert DISCLAIMER.endswith("not investment advice.")


def test_guard_catches_chinese_advice_too():
    assert violates("过去三次你都亏了，建议这次别买。") == ["建议"]
    assert violates("过去三次你都亏了。") == []
