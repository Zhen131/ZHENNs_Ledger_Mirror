"""Page 3 keeps its look (53B S-0): the result sits in the page's state, keyed by the sentence, the language
and the backup, so whatever is clicked afterwards reruns the page without asking the model again. And the
look carries its similar moments' rows: when, which asset, which kind, at what price, in which words, how
they turned out at the light's horizon. Fake candles, a scripted model that counts its calls."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest

from ledger_mirror.agents.client import LocalModel
from ledger_mirror.prices import HOUR_MS, to_ms
from ledger_mirror.ui.data import LookError, LookResult, Moments, load_demo, outcome_of, run_look
from ledger_mirror.ui.state import RESULTS_KEY, SHOWN_KEY, remembered_look
from tests.conftest import SAMPLE
from tests.test_journal import JOURNAL, JOURNAL_FIELDS
from tests.test_no_journal_golden import FIELDS, FIXED_NOW, NOTE
from tests.test_ui_data import write_fields

@pytest.fixture
def demo(tmp_path, sample_backup, fake_store):
    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    return load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=FIXED_NOW, journal=JOURNAL, journal_fields=JOURNAL_FIELDS)


@pytest.fixture
def calls(monkeypatch) -> list[str]:
    """A scripted model; every call is recorded."""
    made: list[str] = []

    def chat_json(self, agent, system, user, schema, temperature, seed=7):
        made.append(agent)
        return FIELDS[agent]

    def chat_text(self, agent, system, user, temperature, seed=7):
        made.append(agent)
        return "You have been here 3 times before, judging by what you wrote."

    monkeypatch.setattr(LocalModel, "chat_json", chat_json)
    monkeypatch.setattr(LocalModel, "chat_text", chat_text)
    return made


def linear_close(moment) -> float:
    """``conftest.linear_candles``: the close of the hour containing ``moment``."""
    return 1000.0 + (to_ms(moment) // HOUR_MS - 490_000)


# ---------------------------------------------------------------- the rows


def test_the_rows_carry_when_what_at_which_price_in_which_words_and_how_it_turned_out(demo, calls):
    result = run_look(NOTE, demo.table, journal=demo.journal, lookup=demo.lookup)
    moments = result.moments
    assert isinstance(moments, Moments) and moments.days == result.light.days == 30
    assert len(moments.trades) == result.matched == 3
    trades = demo.trades.set_index("trade_id")
    for moment in moments.trades:
        row = trades.loc[moment.id]
        assert moment.at == row["moment_utc"] and moment.asset == row["asset_symbol"] and moment.kind == row["type"]
        assert moment.price == float(row["price"])  # a trade's price is its own
        assert moment.words == demo.notes[moment.id]["text"]
        score = demo.table.set_index("trade_id").loc[moment.id, "score_30d"]
        assert moment.score == pytest.approx(score) and moment.outcome == ("right" if score > 0 else "wrong")
    assert [m.at for m in moments.trades] == sorted((m.at for m in moments.trades), reverse=True)  # newest first
    # the diary: j-0001 is the only entry that reads like the note; its price is its hour's close
    assert [m.id for m in moments.journal] == ["j-0001"]
    entry = moments.journal[0]
    assert entry.kind == "journal_buy" and entry.asset == "BTC" and entry.words.startswith("BTC 又拉了")
    assert entry.at.isoformat() == "2025-01-20T13:15:00+00:00" and entry.price == linear_close(entry.at)
    assert entry.score == pytest.approx(demo.journal.set_index("trade_id").loc["j-0001", "score_30d"])


def test_without_a_lookup_or_a_diary_the_rows_are_what_they_can_be(demo, calls):
    assert run_look(NOTE, demo.table, journal=demo.journal).moments is None  # the old callers see no change
    moments = run_look(NOTE, demo.table, lookup=demo.lookup).moments
    assert moments.journal is None and len(moments.trades) == 3


def test_outcome_at_the_lights_horizon():
    assert outcome_of(0.02) == "right"
    assert outcome_of(0.0) == "wrong" and outcome_of(-0.3) == "wrong"  # right means above zero, as the facts count it
    assert outcome_of(None) == "not_due" and outcome_of(math.nan) == "not_due"
    assert outcome_of(0.5, directed=False) == "no_direction"


# ---------------------------------------------------------------- remembered_look: the rules, on a plain dict


def counting():
    made = []

    def compute():
        made.append(1)
        return LookResult(fields=None, field_rows=[], fact_lines=[], paragraph=f"look {len(made)}", disclaimer="", source="model", seconds=0.0, matched=0)

    return made, compute


def test_a_look_is_computed_once_per_sentence_language_and_backup():
    state, (made, compute) = {}, counting()
    first = remembered_look(state, "追一把", True, "zh-CN", "b.json", compute)
    assert len(made) == 1 and state[SHOWN_KEY] == ("追一把", "zh-CN", "b.json")
    # any other click reruns the page without a press: the same look, no new computation
    for _ in range(3):
        assert remembered_look(state, "追一把", False, "zh-CN", "b.json", compute) is first
    # pressing again on the same sentence reuses it; the box emptied keeps it on screen
    assert remembered_look(state, " 追一把 ", True, "zh-CN", "b.json", compute) is first
    assert remembered_look(state, "", False, "zh-CN", "b.json", compute) is first
    assert len(made) == 1
    # another sentence is computed; the first is still remembered
    second = remembered_look(state, "全卖了", True, "zh-CN", "b.json", compute)
    assert second is not first and len(made) == 2 and len(state[RESULTS_KEY]) == 2


def test_a_language_switch_shows_that_languages_look_only_when_there_is_one():
    state, (made, compute) = {}, counting()
    chinese = remembered_look(state, "追一把", True, "zh-CN", "b.json", compute)
    assert remembered_look(state, "追一把", False, "en", "b.json", compute) is None  # nothing computed without a press
    english = remembered_look(state, "追一把", True, "en", "b.json", compute)
    assert remembered_look(state, "追一把", False, "zh-CN", "b.json", compute) is chinese
    assert remembered_look(state, "", False, "en", "b.json", compute) is english
    assert len(made) == 2
    assert remembered_look(state, "追一把", False, "zh-CN", "other.json", compute) is None  # another backup: not this look


def test_an_error_is_shown_once_and_not_remembered():
    state = {}
    error = remembered_look(state, "", True, "en", "b.json", lambda: LookError("empty"))
    assert isinstance(error, LookError) and state[RESULTS_KEY] == {} and SHOWN_KEY not in state
    assert remembered_look(state, "", False, "en", "b.json", lambda: LookError("empty")) is None


# ---------------------------------------------------------------- the page itself (Streamlit's AppTest, in a child process)


def run_page(scenario: str) -> list[dict]:
    """``tests/page_runs.py`` drives page 3 with AppTest in a child process: the pages import Streamlit,
    and the data-layer tests assert this process never does. It prints what it saw after each step."""
    if find_spec("streamlit") is None:  # not importorskip: that would import Streamlit into this process
        pytest.skip("the [ui] extra is not installed")
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, "-m", "tests.page_runs", scenario], cwd=root, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout.splitlines()[-1])


def test_the_page_asks_the_model_once_and_keeps_the_look_through_reruns():
    steps = {step["step"]: step for step in run_page("keeps_the_look")}
    asked = steps["press"]["calls"]
    assert asked > 0 and steps["press"]["light"] and not steps["press"]["exception"]
    for name in ("rerun", "box_emptied", "back_to_chinese"):
        assert steps[name]["light"] and steps[name]["calls"] == asked, name
    assert not steps["english"]["light"] and steps["english"]["calls"] == asked  # the English look is not there yet
    assert steps["english"]["thought"] == steps["press"]["thought"] != ""  # the switch keeps what was typed
    assert steps["box_emptied"]["thought"] == ""
