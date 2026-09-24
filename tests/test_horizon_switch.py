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


# ---------------------------------------------------------------- S-2 on the page (AppTest in a child process): Q-3, Q-4, Q-5


@pytest.fixture(scope="module")
def switched() -> dict[str, dict]:
    import json
    import subprocess
    import sys
    from importlib.util import find_spec
    from pathlib import Path

    if find_spec("streamlit") is None:
        pytest.skip("the [ui] extra is not installed")
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, "-m", "tests.page3_plain_runs", "switching"], cwd=root, capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    steps = json.loads(done.stdout.strip().splitlines()[-1])
    return {step["step"]: step for step in steps} | {"_all": steps}


def test_q3_switching_never_asks_the_model_again(switched):
    asked = switched["press"]["calls"]
    assert asked > 0
    for step in switched["_all"]:
        if step["step"] in ("english", "back_to_chinese", "new_sentence"):
            continue  # a press in English, and a new sentence, do ask: that is a new look
        assert step["calls"] == asked and not step.get("exception"), step["step"]


def test_the_buttons_offer_five_horizons_and_mark_the_sentences_own(switched):
    press = switched["press"]
    assert press["switch"] == {"value": 30, "options": ["1 天", "7 天", "30 天 · 你那句话", "90 天", "120 天"], "label": "看多久以后"}
    assert press["limit_line"] and press["paragraph_note"] == []
    assert switched["english"]["switch"]["options"] == ["1-day", "7-day", "30-day · your sentence", "90-day", "120-day"]


@pytest.mark.parametrize("days", [7, 120, 90, 1])
def test_q4_every_horizon_bound_piece_follows_the_pick(switched, days):
    step = switched[f"days_{days}"]
    assert step["days"] == days and step["switch"]["value"] == days
    assert step["light"] and step["meta"] == f"和你平时所有的买入比 · 看 {days} 天"  # the light and the sentence under it: the view's, byte for byte
    assert step["tables"] and step["marked"] == [[f"{days} 天"]]  # the small tables: the view's; the marked row moved
    assert step["rows"][0] == [f"{d} 天" for d in sorted({7, 30, 90, days})]  # 1 or 120 days adds its row
    assert step["list_header"] == f"{days} 天后" and step["outcomes_as_view"]  # the list's column and right or wrong
    assert step["marks_as_view"]  # the chart's marks coloured by right or wrong at these days


def test_q4_around_a_moment_the_day_mark_moves_with_the_pick(switched):
    assert switched["row"]["around"] and switched["row"]["mark_texts"] == ["买入 · 2,865.5", "+7 天"]
    assert switched["row_90"]["around"] and switched["row_90"]["mark_texts"] == ["买入 · 2,865.5", "+90 天"] and switched["row_90"]["marks_as_view"]


def test_q5_the_paragraph_note_shows_only_off_the_sentences_own_horizon(switched):
    for step in switched["_all"]:
        if "paragraph_note" not in step:
            continue
        if step["days"] == step["default"]:
            assert step["paragraph_note"] == [], step["step"]
        elif step["step"] == "english":
            assert step["paragraph_note"] == ['<p class="lm-horizon-note">The paragraph above speaks of 30 days (your sentence&#x27;s horizon); you are now looking at 90 days.</p>']
        else:
            assert step["paragraph_note"] == [f'<p class="lm-horizon-note">上面这段话说的是 30 天（你那句话的期限）；现在看的是 {step["days"]} 天。</p>'], step["step"]


def test_a_language_switch_keeps_the_pick_and_a_new_sentence_starts_at_its_own(switched):
    assert switched["row_90"]["days"] == 90
    assert not switched["english_not_made_yet"]["light"]  # no English look without a press, as before
    assert switched["english"]["days"] == 90 and switched["english"]["meta"] == "against all your buys · 90-day score" and switched["english"]["tables"]
    assert switched["back_to_chinese"]["days"] == 90 and switched["back_to_chinese"]["switch"]["value"] == 90
    assert switched["new_sentence"]["days"] == 30 and switched["new_sentence"]["switch"]["value"] == 30


def test_the_picked_horizon_is_kept_per_sentence_and_backup_not_per_language():
    from ledger_mirror.ui.state import HORIZON_KEY, pick_days, picked_days

    state: dict = {}
    assert picked_days(state, ("追一把", "zh-CN", "b.json"), 30) == 30
    pick_days(state, ("追一把", "zh-CN", "b.json"), 90)
    assert picked_days(state, ("追一把", "en", "b.json"), 30) == 90  # the other language: the same pick
    assert picked_days(state, ("再追一把", "zh-CN", "b.json"), 7) == 7  # another sentence: its own horizon
    assert picked_days(state, ("追一把", "zh-CN", "other.json"), 30) == 30  # another backup: not this pick
    assert state[HORIZON_KEY] == {("追一把", "b.json"): 90}


# ---------------------------------------------------------------- S-3: the asset buttons wrap instead of running under the switch (51D)


def test_the_asset_buttons_wrap_inside_their_column():
    """At 1440 wide the eighth button ran under the overview switch (51D, 56B S-3); the browser check is in 56C."""
    from ledger_mirror.ui.theme import CSS

    assert '[class*="st-key-kline_asset_"] [data-testid="stButtonGroup"] > div { flex-wrap: wrap; row-gap: 6px; }' in CSS


def test_the_small_tables_scroll_inside_their_card_on_a_phone(monkeypatch):
    """At 375 wide the seven columns were wider than the card and the page scrolled sideways (56B S-4)."""
    from ledger_mirror.ui.theme import CSS

    result = look(monkeypatch, {"valence": "positive", "intent": "buy"}, _table_51d())
    html = components.trades_card(result.block, 30, "zh-CN")
    assert html.count('<div class="lm-plain-wrap"><table class="lm-table lm-plain-table">') == html.count("<table") == 1
    assert ".lm-plain-wrap { overflow-x: auto; }" in CSS


def test_on_a_phone_the_info_note_opens_across_the_light_card(monkeypatch):
    """At 375 wide the note, centred on the ⓘ at a line's start, began 79 px off the screen (56B S-4). Since the 9-24
    patch (55B 第五节 S-10) the mark is pages 1 and 2's: its box opens across the card that holds it, at every width."""
    from ledger_mirror.ui.theme import CSS

    result = look(monkeypatch, {"valence": "positive", "intent": "buy"}, _table_51d())
    card = components.look_result_html(result, "zh-CN")[0]
    assert card.startswith('<div class="lm-card lm-light-card"><div class="lm-light ') and '</div><span class="lm-info lm-info-title" tabindex="0"' in card  # the card holds the mark
    assert ".lm-card:has(> .lm-info), [data-testid=\"stHtml\"]:has(> .lm-info) { position: relative; }" in CSS
    assert ".lm-info-box { display: none; position: absolute; left: 16px; right: 16px; z-index: 1000; max-width: 560px;" in CSS
