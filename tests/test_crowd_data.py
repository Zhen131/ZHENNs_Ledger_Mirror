"""The crowd's mood in the data layer (54B S-2, P-4): with a cache under the data directory every trade and
every diary entry gets the mood of its UTC date (none counted); without one nothing is there. The mood never
reaches the look: the fact sheet the model reads, the similar moments and the lights are the same with and
without it. A made-up cache (every day from 2024-12-01 but one, a level cycling through the five
names) — its numbers mean nothing; they only make every date checkable by hand."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

from ledger_mirror import crowd
from ledger_mirror.agents.client import LocalModel
from ledger_mirror.ui.data import load_demo, run_look
from tests.conftest import SAMPLE
from tests.test_journal import JOURNAL, JOURNAL_FIELDS
from tests.test_no_journal_golden import FIELDS, FIXED_NOW, NOTE
from tests.test_ui_data import write_fields

NAMES = list(crowd.PROVIDER_NAMES)
GAP = date(2025, 1, 12)  # the made-up cache skips this day: trade-sample-001 falls on it


def made_up_value(day: date) -> int:
    return day.toordinal() % 101


def write_made_up_cache(data_dir, until: date = date(2026, 10, 30)) -> None:
    days = [date(2024, 12, 1) + timedelta(days=i) for i in range((until - date(2024, 12, 1)).days + 1)]
    rows = [{"date": d.isoformat(), "value": made_up_value(d), "classification": NAMES[d.toordinal() % 5]} for d in days if d != GAP]
    crowd.write_cache(pd.DataFrame(rows, columns=crowd.CACHE_COLUMNS), data_dir)


@pytest.fixture
def plain(tmp_path, sample_backup, fake_store):
    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    return load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=FIXED_NOW, journal=JOURNAL, journal_fields=JOURNAL_FIELDS)


@pytest.fixture
def with_crowd(tmp_path_factory, sample_backup, fake_store):
    folder = tmp_path_factory.mktemp("crowd_data")
    write_fields(folder / "notes_fields.jsonl", sample_backup)
    write_made_up_cache(folder)
    return load_demo(SAMPLE, folder, fields=folder / "notes_fields.jsonl", store=fake_store, now=FIXED_NOW, journal=JOURNAL, journal_fields=JOURNAL_FIELDS)


def test_without_a_cache_there_is_no_mood_anywhere(plain):
    assert plain.crowd is None and plain.crowd_trades is None and plain.crowd_journal is None


def test_every_trade_and_every_diary_entry_gets_its_utc_dates_mood(with_crowd):
    trades, diary = with_crowd.crowd_trades, with_crowd.crowd_journal
    assert set(trades.moods) == set(with_crowd.trades["trade_id"].astype(str))
    assert set(diary.moods) == set(with_crowd.journal["trade_id"])
    for key, at in with_crowd.lookup.trades_at().items():
        mood = trades.moods[key]
        utc_day = at.tz_convert("UTC").date()
        assert (mood is None) == (utc_day == GAP) and (mood is None or (mood.day, mood.value) == (utc_day, made_up_value(utc_day)))
    # trade-sample-001, 2025-01-12 13:40 UTC: the day the cache lacks, counted as missing
    assert trades.moods["trade-sample-001"] is None and trades.missing == sum(1 for at in with_crowd.lookup.trades_at().values() if at.date() == GAP)
    # j-0001 was written at 2025-01-20 21:15 in UTC+8 = 13:15 UTC, on the 20th
    j1 = diary.moods["j-0001"]
    assert j1.day == date(2025, 1, 20) and j1.value == made_up_value(date(2025, 1, 20)) and j1.level == crowd.LEVELS[date(2025, 1, 20).toordinal() % 5]
    assert diary.missing == 0


def light_key(light):
    """Everything a light is, its 2000 draws included."""
    return (light.kind, light.days, light.level, light.group_due, light.group_right, light.usual, light.p_worse, light.p_better, light.draws.tolist())


def test_the_mood_never_reaches_the_look(plain, with_crowd, monkeypatch):
    """P-4: the same fact sheet, paragraph, lights and similar moments with and without the crowd; the prompts carry no mood."""
    prompts: list[str] = []
    monkeypatch.setattr(LocalModel, "chat_json", lambda self, agent, system, user, schema, temperature, seed=7: prompts.append(user) or FIELDS[agent])
    monkeypatch.setattr(LocalModel, "chat_text", lambda self, agent, system, user, temperature, seed=7: prompts.append(user) or "You have been here 3 times before.")
    results = []
    for demo in (plain, with_crowd):
        for language in ("en", "zh-CN"):
            result = run_look(NOTE, demo.table, language=language, journal=demo.journal, lookup=demo.lookup)
            results.append((language, result))
    for (lang_a, a), (lang_b, b) in zip(results[:2], results[2:]):
        assert lang_a == lang_b
        assert (a.fact_lines, a.journal_lines, a.paragraph, a.matched) == (b.fact_lines, b.journal_lines, b.paragraph, b.matched)
        assert light_key(a.light) == light_key(b.light) and light_key(a.journal_light) == light_key(b.journal_light)
        assert [m.id for m in a.moments.trades] == [m.id for m in b.moments.trades] and [m.id for m in a.moments.journal] == [m.id for m in b.moments.journal]
    half = len(prompts) // 2
    assert prompts[:half] == prompts[half:]  # the model read exactly the same things
    for word in ("Fear", "Greed", "crowd", "Crowd", "恐惧", "贪婪", "人群"):
        assert not any(word in prompt for prompt in prompts), word
    assert with_crowd.table.equals(plain.table)  # the table the look searches is untouched
