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
    assert look.lines()[len(old):] == verdict_lines(look) == [
        "You did not say how long, so the light reads the 30-day scores.",
        "Your usual buys: 4 with a 30-day score, 2 turned out right (50.0%), mean score +1.0%.",
        "Verdict for buys: too few to judge.",
        "Your usual sells: 2 with a 30-day score, 1 turned out right (50.0%), mean score +0.0%.",
        "Verdict for sells: too few to judge.",
    ]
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
    lines = verdict_lines(look)
    assert look.days == days and look.extra == {} and len(lines) == 5  # how far, then usual + verdict for buys and for sells
    assert not any("-day scores of the" in line for line in lines)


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


# ---------------------------------------------------------------- P-2: the four levels on made-up tables


def _book(group: list[float], others: list[float], sells: tuple[float, ...] = ()) -> pd.DataFrame:
    """Buys whose 30-day scores are ``group`` (valence=positive: the similar ones) and ``others``
    (valence=negative), plus a few sells; every horizon carries the same score."""
    rows = [(f"g{i}", "buy", "positive", s) for i, s in enumerate(group)]
    rows += [(f"o{i}", "buy", "negative", s) for i, s in enumerate(others)]
    rows += [(f"s{i}", "sell", "negative", s) for i, s in enumerate(sells)]
    scored = pd.DataFrame(
        [
            {"trade_id": i, "occurred_at": f"2025-01-{1 + n % 28:02d}", "asset_symbol": "BTC", "type": t, "has_words": True,
             "non_decision": False, **{f"score_{h}d": s for h in LOOK_HORIZONS}}
            for n, (i, t, _, s) in enumerate(rows)
        ]
    )
    fields = {i: NoteFields.model_validate({"valence": v, "intent": t}) for i, t, v, _ in rows}
    return mirror_table(scored, fields, {}, horizons=LOOK_HORIZONS)


RIGHT, WRONG = 0.05, -0.05
POSITIVE_BUY = {"valence": "positive", "intent": "buy"}


def test_a_group_clearly_worse_than_the_usual_is_worse():
    look = build_look(thought(**POSITIVE_BUY), _book([WRONG] * 20, [RIGHT] * 60 + [WRONG] * 20))
    light = look.light
    assert (look.main, light.level, light.group_due, light.group_right) == ("buy", "worse", 20, 0)
    assert (light.usual.due, light.usual.right) == (100, 60) and light.p_worse < 0.025 and len(light.draws) == 2000


def test_a_group_clearly_better_than_the_usual_is_better():
    light = build_look(thought(**POSITIVE_BUY), _book([RIGHT] * 20, [RIGHT] * 20 + [WRONG] * 60)).light
    assert (light.level, light.group_right, light.usual.right) == ("better", 20, 40) and light.p_better < 0.025


def test_a_group_like_the_usual_shows_no_clear_difference():
    light = build_look(thought(**POSITIVE_BUY), _book([RIGHT, WRONG] * 10, [RIGHT, WRONG] * 40)).light
    assert light.level == "no_difference" and light.p_worse >= 0.025 and light.p_better >= 0.025


def test_fewer_than_five_due_is_too_few_to_judge():
    light = build_look(thought(**POSITIVE_BUY), _book([WRONG] * 4, [RIGHT] * 96)).light
    assert (light.level, light.group_due) == ("too_few", 4) and len(light.draws) == 0
    # ten similar ones, but only four of them due at 30 days
    table = _book([WRONG] * 10, [RIGHT] * 90)
    table.loc[table["trade_id"].isin([f"g{i}" for i in range(6)]), "score_30d"] = math.nan
    light = build_look(thought(**POSITIVE_BUY), table).light
    assert (light.level, light.group_due, light.usual.due) == ("too_few", 4, 94)


def test_a_group_that_is_the_whole_usual_shows_no_clear_difference():
    light = build_look(thought(**POSITIVE_BUY), _book([WRONG] * 20, [])).light
    assert (light.level, light.group_due, light.usual.due) == ("no_difference", 20, 20) and len(light.draws) == 0


def test_the_usual_counts_silent_trades_and_only_the_same_type():
    table = _book([WRONG] * 6, [RIGHT] * 4, sells=(RIGHT, RIGHT, RIGHT))
    table.loc[table["trade_id"] == "o0", "source"] = "silent"  # a trade without words still belongs to the usual
    look = build_look(thought(**POSITIVE_BUY), table)
    assert look.lights["buy"].usual.due == 10 and look.lights["sell"].usual.due == 3
    assert look.lights["sell"].group_due == 0 and look.lights["sell"].level == "too_few"


# ---------------------------------------------------------------- P-3: the same input, the same draws


def test_judging_twice_gives_the_same_light_and_the_same_draws():
    from ledger_mirror.verdict import judge

    table = _book([RIGHT] * 4 + [WRONG] * 8, [RIGHT, WRONG] * 50)
    first, second = build_look(thought(**POSITIVE_BUY), table), build_look(thought(**POSITIVE_BUY), table)
    assert first.light.level == second.light.level and first.light.p_worse == second.light.p_worse
    assert len(first.light.draws) == 2000 and (first.light.draws == second.light.draws).all()
    a, b = judge([0.1, -0.1, -0.2, -0.3, 0.2, -0.1], [0.1, -0.1] * 30), judge([0.1, -0.1, -0.2, -0.3, 0.2, -0.1], [0.1, -0.1] * 30)
    assert (a.level, a.p_worse, a.p_better) == (b.level, b.p_worse, b.p_better) and (a.draws == b.draws).all()


# ---------------------------------------------------------------- P-4: which light is the main one


@pytest.mark.parametrize(
    "stated, similar, kind",
    [
        ({"intent": "buy"}, {"sell": 9}, "buy"),
        ({"intent": "add", "expectation": "down"}, {}, "buy"),
        ({"intent": "sell"}, {"buy": 9}, "sell"),
        ({"intent": "reduce", "expectation": "up"}, {}, "sell"),
        ({"expectation": "up"}, {"sell": 9}, "buy"),
        ({"expectation": "down"}, {"buy": 9}, "sell"),
        ({"intent": "hold", "expectation": "down"}, {}, "sell"),
        ({"intent": "wait", "expectation": "up"}, {}, "buy"),
        ({"valence": "negative"}, {"buy": 2, "sell": 5}, "sell"),
        ({"expectation": "unsure"}, {"buy": 5, "sell": 2}, "buy"),
        ({"valence": "negative"}, {"buy": 3, "sell": 3}, "buy"),
        ({"intent": "hold"}, {}, "buy"),
    ],
)
def test_the_main_light_follows_intent_then_expectation_then_the_larger_type(stated, similar, kind):
    from ledger_mirror.verdict import main_kind

    assert main_kind(thought(**stated), similar) == kind


def test_the_main_light_is_shown_even_when_no_similar_trade_is_of_its_type():
    look = build_look(thought(valence="positive", intent="sell"), _book([WRONG] * 6, [RIGHT] * 4, sells=(RIGHT,)))
    assert look.main == "sell" and look.shown() == ["buy", "sell"] and look.light.level == "too_few"


# ---------------------------------------------------------------- the fixed words and the template sentence


def test_the_verdict_lines_and_the_template_sentence_use_the_fixed_words():
    from ledger_mirror.i18n import text
    from ledger_mirror.look import look_template, template_summary, verdict_sentence

    look = build_look(thought(**POSITIVE_BUY), _book([WRONG] * 20, [RIGHT] * 60 + [WRONG] * 20))
    lines = verdict_lines(look)
    assert lines[1] == "Your usual buys: 100 with a 30-day score, 60 turned out right (60.0%), mean score +1.0%."
    assert lines[2] == "Verdict for buys: worse than your usual." and len(lines) == 3
    assert verdict_sentence(look) == "Compared by the 30-day score with all your buys: worse than your usual."
    assert look_template(look) == template_summary(look.facts) + " " + verdict_sentence(look)
    zh = verdict_lines(look, "zh-CN")
    assert zh[1] == "你平时的买入：30 天到期 100 笔，对 60 笔（60.0%），平均成绩 +1.0%。" and zh[2] == "买入的结论：比平时差。"
    assert look_template(look, "zh-CN") == template_summary(look.facts, "zh-CN") + "按 30 天成绩，和你所有的买入比：比平时差。"
    words = {level: (text("en", f"verdict.level.{level}"), text("zh-CN", f"verdict.level.{level}")) for level in ("worse", "better", "no_difference", "too_few")}
    assert words == {
        "worse": ("worse than your usual", "比平时差"),
        "better": ("better than your usual", "比平时好"),
        "no_difference": ("no clear difference from your usual", "看不出差别"),
        "too_few": ("too few to judge", "次数太少，不下结论"),
    }


def test_no_usual_due_at_the_light_horizon_is_said_plainly():
    look = build_look(thought(valence="positive", horizon="years"), _table(horizons=(7, 30, 90)))
    assert verdict_lines(look)[1:3] == ["Your usual buys: none has a 120-day score yet.", "Verdict for buys: too few to judge."]


def looks_at_every_level():
    """Looks whose main light is each of the four levels, at 1, 7, 30 and 120 days; for the language and advice guards."""
    return [
        build_look(thought(**POSITIVE_BUY, horizon="intraday"), _book([WRONG] * 20, [RIGHT] * 60 + [WRONG] * 20, sells=(RIGHT, WRONG))),
        build_look(thought(**POSITIVE_BUY, horizon="years"), _book([RIGHT] * 20, [RIGHT] * 20 + [WRONG] * 60)),
        build_look(thought(**POSITIVE_BUY, horizon="days"), _book([RIGHT, WRONG] * 10, [RIGHT, WRONG] * 40)),
        build_look(thought(valence="positive", intent="sell"), _book([WRONG] * 3, [RIGHT] * 5, sells=(RIGHT,))),
        build_look(thought(valence="neutral"), _book([WRONG] * 3, [RIGHT] * 5)),
    ]


def test_looks_at_every_level_cover_the_four_levels():
    assert [look.light.level for look in looks_at_every_level()] == ["worse", "better", "no_difference", "too_few", "too_few"]
