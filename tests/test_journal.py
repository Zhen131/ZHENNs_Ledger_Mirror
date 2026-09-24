"""The diary (52B S-4): read, score, direction, found on its own. Offline, fake candles, no model.
The fixture ``samples/sample_journal*.jsonl`` is ten invented entries; nothing here reads a private file."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
import pytest

from ledger_mirror.backup import load_backup
from ledger_mirror.journal import (
    JournalError,
    build_journal,
    direction_of,
    journal_lines,
    journal_markets,
    journal_table,
    load_journal,
    load_journal_fields,
)
from ledger_mirror.look import build_look
from ledger_mirror.prices import CANDLE_COLUMNS, HOUR_MS, CandleStore, to_ms
from ledger_mirror.schema import NoteFields
from ledger_mirror.verdict import LOOK_HORIZONS
from tests.conftest import SAMPLE, CountingFetcher, utc

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
JOURNAL = SAMPLES / "sample_journal.jsonl"
JOURNAL_FIELDS = SAMPLES / "sample_journal_fields.jsonl"
NOW = utc(2026, 9, 19)
H0 = to_ms(utc(2024, 12, 1)) // HOUR_MS


def rising_candles(symbol, start, end) -> pd.DataFrame:
    """Hourly closes 1000 + (hours since 2024-12-01): always positive, rising by 1 an hour."""
    cursor = to_ms(start) - to_ms(start) % HOUR_MS
    rows = []
    while cursor <= to_ms(end):
        close = 1000.0 + (cursor // HOUR_MS - H0)
        rows.append([cursor, close, close, close, close, 1.0])
        cursor += HOUR_MS
    return pd.DataFrame(rows, columns=CANDLE_COLUMNS)


def expected_move(at_utc, days: int) -> float:
    """By hand: the close of the hour containing ``at`` is 1000 + (h − H0); N days later it is 24·N higher."""
    h = to_ms(at_utc) // HOUR_MS
    return 24 * days / (1000.0 + (h - H0))


@pytest.fixture
def rising_store(tmp_path):
    fetcher = CountingFetcher(rising_candles)
    return CandleStore(tmp_path, fetchers={"binance": fetcher, "okx": fetcher})


@pytest.fixture
def diary(rising_store):
    entries = load_journal(JOURNAL)
    markets = journal_markets(load_backup(SAMPLE), entries, rising_store)
    return journal_table(entries, load_journal_fields(JOURNAL_FIELDS), rising_store, markets, now=NOW)


# ---------------------------------------------------------------- reading


def test_the_fixture_is_small_and_invented():
    assert len(JOURNAL.read_text(encoding="utf-8").splitlines()) == 10 and len(JOURNAL_FIELDS.read_text(encoding="utf-8").splitlines()) == 9


def test_read_the_diary_with_an_empty_asset_and_an_offset():
    entries = load_journal(JOURNAL)
    assert [e.id for e in entries] == [f"j-{i:04d}" for i in range(1, 11)]
    first, seventh = entries[0], entries[6]
    assert first.at == "2025-01-20T21:15:00+08:00" and first.moment_utc == utc(2025, 1, 20, 13, 15) and first.asset == "BTC"
    assert seventh.asset is None and entries[8].asset is None and "好开心" in seventh.text
    fields = load_journal_fields(JOURNAL_FIELDS)
    assert len(fields) == 9 and "j-0010" not in fields and fields["j-0002"].value_of("intent") == "add"


def test_a_malformed_diary_is_refused_with_its_line(tmp_path):
    bad = tmp_path / "journal.jsonl"
    bad.write_text(json.dumps({"id": "j-1", "at": "2025-01-01T00:00:00+00:00", "text": "no asset key"}) + "\n", encoding="utf-8")
    with pytest.raises(JournalError, match="line 1"):
        load_journal(bad)
    bad.write_text(json.dumps({"id": "j-1", "at": "2025-01-01T00:00:00", "asset": None, "text": "x"}) + "\n", encoding="utf-8")
    with pytest.raises(JournalError, match="no offset"):
        load_journal(bad)


# ---------------------------------------------------------------- direction


@pytest.mark.parametrize(
    "stated, direction",
    [
        ({"intent": "buy"}, "buy"),
        ({"intent": "add", "expectation": "down"}, "buy"),
        ({"intent": "sell"}, "sell"),
        ({"intent": "reduce", "expectation": "up"}, "sell"),
        ({"intent": "hold", "expectation": "up"}, "buy"),
        ({"intent": "wait", "expectation": "down"}, "sell"),
        ({"expectation": "up"}, "buy"),
        ({"expectation": "down"}, "sell"),
        ({"intent": "hold", "expectation": "unsure"}, "none"),
        ({"intent": "wait"}, "none"),
        ({"valence": "positive"}, "none"),
    ],
)
def test_direction_follows_intent_then_expectation(stated, direction):
    assert direction_of(NoteFields.model_validate(stated)) == direction


def test_an_entry_never_extracted_has_no_direction():
    assert direction_of(None) == "none"


# ---------------------------------------------------------------- scoring, checked by hand


def test_scores_start_from_the_close_of_the_entrys_own_hour(diary):
    by_id = diary.set_index("trade_id")
    assert list(diary["type"]) == ["buy", "buy", "sell", "sell", "buy", "sell", "buy", "none", "none", "none"]
    assert (diary["source"] == "journal").all() and diary["has_words"].all()
    for n in LOOK_HORIZONS:
        assert f"score_{n}d" in diary and f"move_{n}d" in diary
    entries = {e.id: e for e in load_journal(JOURNAL)}
    for entry_id in ("j-0001", "j-0003", "j-0007"):
        for n in (1, 30, 120):
            move = expected_move(entries[entry_id].moment_utc, n)
            assert by_id.loc[entry_id, f"move_{n}d"] == pytest.approx(move, abs=1e-12)
            sign = 1 if by_id.loc[entry_id, "type"] == "buy" else -1
            assert by_id.loc[entry_id, f"score_{n}d"] == pytest.approx(sign * move, abs=1e-12)
    # j-0001 by hand: 2025-01-20 13:15 UTC is hour H0 + 1213, so the close is 2213 and 30 days later 2933
    assert by_id.loc["j-0001", "move_30d"] == pytest.approx(720 / 2213, abs=1e-12)


def test_an_entry_without_an_asset_is_measured_on_btc(diary):
    by_id = diary.set_index("trade_id")
    assert by_id.loc["j-0007", "asset_symbol"] == "BTC" and not by_id.loc["j-0007", "asset_given"]
    assert by_id.loc["j-0001", "asset_given"]


def test_no_direction_keeps_the_move_and_no_score(diary):
    by_id = diary.set_index("trade_id")
    for entry_id in ("j-0008", "j-0009"):
        assert math.isnan(by_id.loc[entry_id, "score_30d"]) and by_id.loc[entry_id, "move_30d"] > 0
    # j-0010 was written four days before "now": its 1-day move is due, its 7-day one is not; it was never extracted
    assert by_id.loc["j-0010", "valence"] == "silent" and by_id.loc["j-0010", "move_1d"] > 0 and math.isnan(by_id.loc["j-0010", "move_7d"])


# ---------------------------------------------------------------- the diary's own block: found apart, its own usual, its own light


def test_similar_entries_are_found_in_the_diary_alone(diary):
    look = build_look(NoteFields.model_validate({"valence": "positive"}), _trades(), diary)
    journal = look.journal
    assert list(journal.facts.matched["trade_id"]) == ["j-0001", "j-0002", "j-0005", "j-0007"]
    assert journal.facts.matched_on == ["valence"] and set(journal.facts.by_type) == {"buy"}
    assert look.facts.matched["trade_id"].str.startswith("t").all()  # the trades never see a diary entry
    lines = journal_lines(journal)
    assert lines[:2] == ["Diary entries written without an order that read like this: 4, matched on valence=positive.", "Of those, 4 lean to buying."]
    assert lines[2].startswith("  Had you acted on them, 7 days later: 4 due, 4 turned out right, mean score +")
    assert lines[-2].startswith("Your usual diary entries leaning to buying: 4 with a 30-day score, 4 turned out right (100.0%)")
    assert lines[-1] == "Verdict for diary entries leaning to buying: too few to judge."
    assert look.lines() == look.trade_lines() + lines and look.sheet().endswith(lines[-1])


def test_entries_without_direction_enter_no_usual_and_are_reported_apart(diary):
    journal = build_journal(NoteFields.model_validate({"valence": "positive"}), diary, 30)
    assert journal.lights["buy"].usual.due == 4 and journal.lights["sell"].usual.due == 3  # 10 entries: 4 buy, 3 sell, 3 none
    wide = pd.concat([diary] + [diary.assign(trade_id=diary["trade_id"] + f"-{k}") for k in range(2)], ignore_index=True)
    wide.loc[wide["type"] == "none", "valence"] = "positive"
    journal = build_journal(NoteFields.model_validate({"valence": "positive"}), wide, 30)
    assert journal.neither == 9 and journal.lights["buy"].usual.due == 12 and journal.lights["buy"].group_due == 12
    line = [x for x in journal_lines(journal) if "lean neither way" in x]
    assert line == [f"9 of them lean neither way: 30 days later the price had moved {journal.neither_move.mean * 100:+.1f}% on average (6 due)."]


def test_fewer_than_three_similar_entries_give_dates_only(diary):
    journal = build_journal(NoteFields.model_validate({"intent": "reduce"}), diary, 30)
    lines = journal_lines(journal)
    assert lines[0] == "Diary entries written without an order that read like this: 1 (matched on intent=reduce), on 2025-04-18. Fewer than 3: too few to average, so no scores are given."
    assert journal.main == "sell" and lines[1:] == [
        "Your usual diary entries leaning to selling: 3 with a 30-day score, 0 turned out right (0.0%), mean score "
        + f"{journal.lights['sell'].usual.mean * 100:+.1f}%.",
        "Verdict for diary entries leaning to selling: too few to judge.",
    ]
    none = build_journal(NoteFields.model_validate({"reason": "social"}), diary, 30)
    assert journal_lines(none)[0] == "Diary entries written without an order that read like this: none."


def test_the_light_horizon_of_one_hundred_twenty_days_is_added_to_had_you_acted(diary):
    journal = build_journal(NoteFields.model_validate({"valence": "positive", "horizon": "years"}), diary, 120)
    assert set(journal.facts.by_type["buy"].horizons) == {7, 30, 90, 120}
    assert any(line.startswith("  Had you acted on them, 120 days later: 4 due") for line in journal_lines(journal))


def test_the_diary_lines_in_chinese_carry_the_same_numbers_and_no_advice(diary):
    from collections import Counter

    from ledger_mirror.agents.summarizer import violates
    from tests.test_i18n import NUMBER

    for spec in ({"valence": "positive"}, {"intent": "reduce"}, {"reason": "social"}, {"valence": "positive", "horizon": "intraday"}):
        now = NoteFields.model_validate(spec)
        journal = build_journal(now, diary, build_look(now, _trades()).days)
        english, chinese = "\n".join(journal_lines(journal)), "\n".join(journal_lines(journal, "zh-CN"))
        assert Counter(NUMBER.findall(english)) == Counter(NUMBER.findall(chinese)), spec
        assert violates(english) == [] and violates(chinese) == [] and "只写没下单的日记" in chinese


# ---------------------------------------------------------------- without a diary nothing changes


def _trades():
    rows = [(f"t{i}", "buy", "positive" if i < 3 else "negative", 0.05 if i % 2 else -0.05) for i in range(8)]
    scored = pd.DataFrame(
        [{"trade_id": i, "occurred_at": f"2025-02-0{n + 1}", "asset_symbol": "BTC", "type": t, "has_words": True, "non_decision": False,
          **{f"score_{h}d": s for h in LOOK_HORIZONS}} for n, (i, t, _, s) in enumerate(rows)]
    )
    from ledger_mirror.mirror import mirror_table

    return mirror_table(scored, {i: NoteFields.model_validate({"valence": v}) for i, _, v, _ in rows}, {}, horizons=LOOK_HORIZONS)


def test_without_a_diary_the_look_is_exactly_the_trades(diary):
    now = NoteFields.model_validate({"valence": "positive"})
    without, with_diary = build_look(now, _trades()), build_look(now, _trades(), diary)
    assert without.journal is None and without.journal_lines() == [] and without.lines() == without.trade_lines()
    assert with_diary.trade_lines() == without.trade_lines() and with_diary.sheet().startswith(without.sheet() + "\n")
    assert with_diary.lights["buy"].level == without.lights["buy"].level


def test_run_look_carries_the_diary_block_apart_and_the_model_does_not_read_it(diary, monkeypatch):
    from ledger_mirror.agents.client import LocalModel
    from ledger_mirror.ui.data import run_look
    from tests.test_no_journal_golden import FIELDS

    prompts: list[str] = []
    monkeypatch.setattr(LocalModel, "chat_json", lambda self, agent, system, user, schema, temperature, seed=7: FIELDS[agent])
    monkeypatch.setattr(LocalModel, "chat_text", lambda self, agent, system, user, temperature, seed=7: prompts.append(user) or "You have been here before.")
    without = run_look("又涨了，怕错过，追一点。", _trades())
    result = run_look("又涨了，怕错过，追一点。", _trades(), journal=diary)
    assert without.journal_lines is None and result.fact_lines == without.fact_lines
    assert result.journal_lines and result.journal_lines[0].startswith("Diary entries written without an order that read like this:")
    assert result.journal_lines[-1] not in prompts[-1] and result.journal_lines[-1] not in prompts[0]  # 55B 第五节 S-8: the model reads no diary
    assert "diary" not in prompts[-1].lower() and prompts[-1] == prompts[0]  # with or without a diary, the model reads the same sheet
    chinese = run_look("又涨了，怕错过，追一点。", _trades(), language="zh-CN", journal=diary)
    assert chinese.journal_lines[0].startswith("只写没下单的日记里")
