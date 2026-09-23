"""The light on page 3 (52B): how far it looks, the usual, the verdict. Offline, no model."""

from __future__ import annotations

import math

import pandas as pd
import pytest

from ledger_mirror.look import build_facts, build_look, fact_lines, verdict_lines
from ledger_mirror.mirror import mirror_table
from ledger_mirror.schema import NoteFields
from ledger_mirror.verdict import LIGHT_DAYS, LOOK_HORIZONS, light_days
from tests.conftest import SAMPLE, utc, write_cached_candles


def thought(**stated) -> NoteFields:
    return NoteFields.model_validate(stated)


# ---------------------------------------------------------------- P-1: the six cells of the horizon table


def test_intraday_looks_one_day_on():
    assert light_days(thought(horizon="intraday")) == 1


def test_days_looks_seven_days_on():
    # 「七天内会赚」 is extracted as horizon = days
    assert light_days(thought(horizon="days", expectation="up")) == 7


def test_weeks_looks_thirty_days_on():
    assert light_days(thought(horizon="weeks")) == 30


def test_months_looks_ninety_days_on():
    assert light_days(thought(horizon="months")) == 90


def test_years_looks_one_hundred_twenty_days_on():
    assert light_days(thought(horizon="years")) == 120


def test_no_horizon_looks_thirty_days_on():
    assert light_days(thought(valence="positive")) == 30 == LIGHT_DAYS["unstated"]
    assert set(LIGHT_DAYS.values()) <= set(LOOK_HORIZONS)


# ---------------------------------------------------------------- the table carries five horizons; the sheet keeps its old lines


def _table(horizons=LOOK_HORIZONS):
    """Six trades with words (four buys, two sells, valence=positive) and one silent buy."""
    rows = [
        ("a", "2025-01-01", "buy", True, (0.01, 0.05, 0.10, 0.20, 0.30)),
        ("b", "2025-02-01", "buy", True, (-0.01, -0.05, -0.10, -0.20, -0.40)),
        ("c", "2025-03-01", "buy", True, (0.02, 0.02, 0.04, math.nan, math.nan)),
        ("d", "2025-04-01", "buy", True, (0.03, math.nan, math.nan, math.nan, math.nan)),
        ("e", "2025-05-01", "sell", True, (0.01, 0.01, 0.02, 0.03, 0.04)),
        ("f", "2025-06-01", "sell", True, (-0.01, -0.01, -0.02, -0.03, math.nan)),
        ("g", "2025-07-01", "buy", False, (0.0, 0.0, 0.0, 0.0, 0.0)),
    ]
    scored = pd.DataFrame(
        [
            {"trade_id": i, "occurred_at": d, "asset_symbol": "BTC", "type": t, "has_words": w, "non_decision": False,
             **{f"score_{n}d": s for n, s in zip(LOOK_HORIZONS, scores)}}
            for i, d, t, w, scores in rows
        ]
    )
    fields = {i: NoteFields.model_validate({"valence": "positive", "intent": "buy"}) for i, _, _, w, _ in rows if w}
    return mirror_table(scored, fields, {}, horizons=horizons)


def test_look_keeps_the_old_lines_and_adds_the_light_after_them():
    table = _table()
    now = thought(valence="positive")
    look = build_look(now, table)
    old = fact_lines(build_facts(now, table))
    assert look.facts.lines == old and look.lines()[: len(old)] == old
    assert look.lines()[len(old):] == verdict_lines(look) == ["You did not say how long, so the light reads the 30-day scores."]
    assert look.sheet() == "\n".join(old + verdict_lines(look))
    assert look.facts.sheet() == "\n".join(old)  # the old sheet itself is untouched


@pytest.mark.parametrize("horizon, days", [("intraday", 1), ("years", 120)])
def test_one_or_one_hundred_twenty_days_add_a_line_for_that_horizon(horizon, days):
    look = build_look(thought(valence="positive", horizon=horizon), _table())
    assert look.days == days and set(look.extra) == {"buy", "sell"}
    lines = verdict_lines(look)
    assert lines[0] == f"The horizon you gave is {horizon}, so the light reads the {days}-day scores."
    if days == 1:
        assert lines[1] == "1-day scores of the buys: 4 due, 3 turned out right, mean score +1.2%, worst -1.0%, best +3.0%."
        assert lines[2] == "1-day scores of the sells: 2 due, 1 turned out right, mean score +0.0%, worst -1.0%, best +1.0%."
    else:
        assert lines[1] == "120-day scores of the buys: 2 due, 1 turned out right, mean score -5.0%, worst -40.0%, best +30.0%."
        assert lines[2] == "120-day scores of the sells: 1 due, 1 turned out right, mean score +4.0%, worst +4.0%, best +4.0%."
    zh = verdict_lines(look, "zh-CN")
    assert zh[0] == f"你说的期限是{'日内' if days == 1 else '几年'}，所以灯看 {days} 天。" and zh[1].startswith(f"买入的 {days} 天成绩：")


@pytest.mark.parametrize("horizon, days", [("days", 7), ("weeks", 30), ("months", 90)])
def test_seven_thirty_ninety_days_add_no_extra_line(horizon, days):
    look = build_look(thought(valence="positive", horizon=horizon), _table())
    assert look.days == days and look.extra == {} and len(verdict_lines(look)) == 1


def test_a_table_without_the_light_horizon_column_adds_no_extra_line():
    look = build_look(thought(valence="positive", horizon="years"), _table(horizons=(7, 30, 90)))
    assert look.days == 120 and look.extra == {}


def test_the_look_table_has_five_score_columns_and_the_mirror_csv_three(tmp_path, sample_backup, capsys):
    from ledger_mirror.cli import main
    from ledger_mirror.ui.data import load_demo
    from tests.test_ui_data import write_fields

    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    write_cached_candles(tmp_path, ("BTC", "SOL", "ETH", "DOGE"), utc(2024, 12, 1), utc(2026, 9, 19))
    demo = load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", offline=True, now=utc(2026, 9, 19))
    assert [c for c in demo.table.columns if c.startswith("score_")] == [f"score_{n}d" for n in LOOK_HORIZONS]
    assert main(["--data-dir", str(tmp_path), "--offline", "mirror", str(SAMPLE), "--fields", str(tmp_path / "notes_fields.jsonl")]) == 0
    csv = pd.read_csv(tmp_path / "mirror_table.csv")
    assert [c for c in csv.columns if c.startswith("score_")] == ["score_7d", "score_30d", "score_90d"]
