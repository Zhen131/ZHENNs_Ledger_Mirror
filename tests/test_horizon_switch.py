"""56B: page 3's horizon switch. Every horizon is computed once when the look is made (S-1); the buttons only
pick one (S-2). The data tests run without Streamlit; the page runs in a child process (``tests.page3_plain_runs``)."""

from __future__ import annotations

import pytest

from ledger_mirror.agents.client import LocalModel
from ledger_mirror.ui import components, kline
from ledger_mirror.ui.data import LookResult, load_demo, run_look
from ledger_mirror.verdict import LOOK_HORIZONS
from tests.conftest import SAMPLE
from tests.test_journal import JOURNAL, JOURNAL_FIELDS
from tests.test_model_sheet import _table_51d
from tests.test_no_journal_golden import FIELDS, FIXED_NOW, NOTE
from tests.test_page3_plain import look
from tests.test_ui_data import write_fields
from tests.test_verdict import RIGHT, WRONG, _book


@pytest.fixture
def demo(tmp_path, sample_backup, fake_store):
    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    return load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=FIXED_NOW, journal=JOURNAL, journal_fields=JOURNAL_FIELDS)


def sample_look(demo, monkeypatch, language: str = "zh-CN") -> LookResult:
    monkeypatch.setattr(LocalModel, "chat_json", lambda self, agent, system, user, schema, temperature, seed=7: FIELDS[agent])
    monkeypatch.setattr(LocalModel, "chat_text", lambda self, agent, system, user, temperature, seed=7: "You have been here 3 times before, judging by what you wrote.")
    result = run_look(NOTE, demo.table, language=language, journal=demo.journal, lookup=demo.lookup)
    assert isinstance(result, LookResult)
    return result


def light_numbers(light) -> tuple:
    return (light.kind, light.days, light.level, light.group_due, light.group_right, light.usual.due, light.usual.right, light.usual.mean, light.p_worse, light.p_better)


# ---------------------------------------------------------------- Q-1: five horizons at once; the default is 55's page, item by item


@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_every_horizon_is_computed_and_the_default_one_is_what_55_shows(demo, monkeypatch, language):
    result = sample_look(demo, monkeypatch, language)
    assert sorted(result.views) == list(LOOK_HORIZONS)
    default = result.views[result.light.days]
    assert default.days == result.light.days == 30
    assert light_numbers(default.light) == light_numbers(result.light)
    assert light_numbers(default.journal_light) == light_numbers(result.journal_light)
    assert components.light_card(default.light, language) == components.look_result_html(result, language)[0]
    assert components.conclusion(default.light, "look", language) == components.conclusion(result.light, "look", language)
    assert components.trades_card(default.block, 30, language) == components.trades_card(result.block, 30, language)
    assert components.journal_card(default.journal_block, 30, language) == components.journal_card(result.journal_block, 30, language)
    assert default.moments == result.moments  # the list's rows, their scores and right or wrong: the marks' colours
    assert [kline.colour_of(m.outcome) for m in default.moments.trades] == [kline.colour_of(m.outcome) for m in result.moments.trades]


def test_the_other_horizons_score_the_same_moments_at_their_own_days(demo, monkeypatch):
    result = sample_look(demo, monkeypatch)
    ids = [m.id for m in result.moments.trades]
    for days, view in result.views.items():
        assert view.moments.days == view.light.days == view.journal_light.days == days
        assert [m.id for m in view.moments.trades] == ids  # the same moments, found once
        column = f"score_{days}d"
        for moment in view.moments.trades:
            score = demo.table.set_index("trade_id").loc[moment.id, column]
            assert (moment.score is None) == (score != score) and (moment.score is None or moment.score == pytest.approx(score))


def test_a_view_at_seven_days_carries_the_seven_day_light():
    """The 51D book: 27 of 119 right at 30 days, 40 at 7 — the 7-day view says 40, the 30-day one 27."""
    from ledger_mirror.look import build_look
    from ledger_mirror.schema import NoteFields
    from ledger_mirror.ui.data import views_of

    table = _table_51d()
    built = build_look(NoteFields.model_validate({"valence": "positive", "intent": "buy"}), table)
    views = views_of(built, table, None, None, "zh-CN")
    assert (views[7].light.group_due, views[7].light.group_right) == (119, 40)
    assert (views[30].light.group_due, views[30].light.group_right) == (119, 27)
    assert views[30].light.level == built.light.level == "worse"


# ---------------------------------------------------------------- Q-2: the same thought, the same horizon, the same light — five horizons


def test_the_same_thought_twice_gets_the_same_light_at_every_horizon(monkeypatch):
    table = _book([RIGHT] * 4 + [WRONG] * 8, [RIGHT, WRONG] * 50)
    first = look(monkeypatch, {"valence": "positive", "intent": "buy"}, table)
    second = look(monkeypatch, {"valence": "positive", "intent": "buy"}, table)
    for days in LOOK_HORIZONS:
        assert light_numbers(first.views[days].light) == light_numbers(second.views[days].light), days
        assert (first.views[days].light.draws == second.views[days].light.draws).all(), days


# ---------------------------------------------------------------- none similar, or none due at a horizon: too few, no error


def test_no_similar_moment_gives_too_few_at_every_horizon(monkeypatch):
    result = look(monkeypatch, {"valence": "neutral"}, _book([WRONG] * 5, [RIGHT] * 5))
    assert result.matched == 0
    for days, view in result.views.items():
        assert view.light.level == "too_few" and view.light.group_due == 0
        assert components.conclusion(view.light, "look", "zh-CN") == f"像这样的买入，满 {days} 天的只有 0 笔，太少，不下结论。"
        components.trades_card(view.block, days, "zh-CN")  # renders without an error


def test_a_table_without_a_horizons_scores_gives_too_few_there(monkeypatch):
    from tests.test_i18n import _facts_table  # 7, 30 and 90 days only: nothing is due at 1 or 120

    result = look(monkeypatch, {"valence": "positive", "intent": "buy"}, _facts_table())
    for days in (1, 120):
        view = result.views[days]
        assert view.light.level == "too_few" and view.light.group_due == 0
        html = components.trades_card(view.block, days, "zh-CN")
        assert f'<tr class="lm-plain-on"><td class="lm-field">{days} 天</td><td class="lm-num">0</td>' in html
