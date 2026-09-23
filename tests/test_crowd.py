"""The crowd's mood (54B S-1, S-2, P-1): read alternative.me's Fear & Greed Index, cache it, read the
cache offline (none is not an error), and give each moment the index of its UTC date. The fixture
``tests/fng_sample.json`` is seven days of the public index exactly as the API returned them on
2026-09-23 (newest first, 2024-10-26 missing as it is in the real series). No network here."""

from __future__ import annotations

import json
from argparse import Namespace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from ledger_mirror import crowd
from ledger_mirror.cli import main, run_crowd

SAMPLE = Path(__file__).resolve().parent / "fng_sample.json"


def payload() -> dict:
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


class FakeGet:
    """Stands in for ``requests.get``: records what was asked, answers with the fixture."""

    def __init__(self, body: object):
        self.body, self.calls = body, []

    def __call__(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        body = self.body

        class Response:
            def raise_for_status(self):
                return None

            def json(self):
                return body

        return Response()


# ---------------------------------------------------------------- parse


def test_parse_gives_utc_dates_oldest_first_with_the_providers_names():
    frame = crowd.parse(payload())
    assert list(frame.columns) == ["date", "value", "classification"]
    assert frame.values.tolist() == [
        ["2018-02-01", 30, "Fear"], ["2018-02-02", 15, "Extreme Fear"], ["2024-10-25", 72, "Greed"], ["2024-10-27", 74, "Greed"],
        ["2026-09-21", 70, "Greed"], ["2026-09-22", 78, "Extreme Greed"], ["2026-09-23", 71, "Greed"],
    ]  # timestamp 1790121600 is 2026-09-23 00:00 UTC


def test_the_five_levels_are_the_providers_own_in_its_order():
    assert crowd.PROVIDER_NAMES == {"Extreme Fear": "extreme_fear", "Fear": "fear", "Neutral": "neutral", "Greed": "greed", "Extreme Greed": "extreme_greed"}
    assert crowd.LEVELS == tuple(crowd.PROVIDER_NAMES.values())


@pytest.mark.parametrize(
    "bad",
    [[], {"data": "x"}, {"data": [{"value": "50", "timestamp": "1790121600"}]},
     {"data": [{"value": "50", "value_classification": "Euphoria", "timestamp": "1790121600"}]},
     {"data": [{"value": "150", "value_classification": "Greed", "timestamp": "1790121600"}]}],
)
def test_parse_refuses_what_is_not_the_index(bad):
    with pytest.raises(crowd.CrowdError):
        crowd.parse(bad)


def test_a_day_given_twice_keeps_the_last():
    body = {"data": [{"value": "10", "value_classification": "Extreme Fear", "timestamp": "1790121600"},
                     {"value": "71", "value_classification": "Greed", "timestamp": "1790121600"}]}
    assert crowd.parse(body).values.tolist() == [["2026-09-23", 71, "Greed"]]


# ---------------------------------------------------------------- the cache, online and offline


def test_update_asks_once_for_the_whole_index_and_nothing_else_then_caches_it(tmp_path):
    get = FakeGet(payload())
    frame = crowd.update(tmp_path, get=get)
    assert get.calls == [("https://api.alternative.me/fng/", {"limit": 0})]  # no ledger content in the request
    path = tmp_path / "crowd" / "fng_daily.csv"
    assert path.read_text(encoding="utf-8").splitlines()[:2] == ["date,value,classification", "2018-02-01,30,Fear"]
    assert crowd.load_cache(tmp_path).equals(frame) and len(frame) == 7


def test_offline_reads_the_cache_only_and_no_cache_is_none_not_an_error(tmp_path):
    assert crowd.update(tmp_path, offline=True) is None and crowd.load_index(tmp_path) is None
    assert not (tmp_path / "crowd").exists()  # reading never creates the folder
    crowd.write_cache(crowd.parse(payload()), tmp_path)
    get = FakeGet({"data": []})
    assert len(crowd.update(tmp_path, offline=True, get=get)) == 7 and get.calls == []


def test_a_cache_that_is_not_one_is_refused(tmp_path):
    (tmp_path / "crowd").mkdir()
    (tmp_path / "crowd" / "fng_daily.csv").write_text("date,value,level\n2026-09-23,71,Greed\n", encoding="utf-8")
    with pytest.raises(crowd.CrowdError):
        crowd.load_cache(tmp_path)


def test_the_command_prints_the_days_and_the_last_seven(tmp_path, capsys):
    assert run_crowd(Namespace(offline=False), tmp_path, get=FakeGet(payload())) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == f"crowd: 7 days in {tmp_path / 'crowd' / 'fng_daily.csv'}, 2018-02-01 to 2026-09-23"
    assert out[1:] == ["last 7 days:", "  2018-02-01   30  Fear", "  2018-02-02   15  Extreme Fear", "  2024-10-25   72  Greed",
                       "  2024-10-27   74  Greed", "  2026-09-21   70  Greed", "  2026-09-22   78  Extreme Greed", "  2026-09-23   71  Greed"]


def test_the_command_offline_without_a_cache_says_so_and_succeeds(tmp_path, capsys):
    assert main(["--data-dir", str(tmp_path), "--offline", "crowd"]) == 0
    assert capsys.readouterr().out.strip() == (
        f"crowd: no cache at {tmp_path / 'crowd' / 'fng_daily.csv'}; run `ledger-mirror crowd` without --offline to fetch it")


def test_the_command_reports_a_bad_payload_without_writing(tmp_path, capsys):
    assert run_crowd(Namespace(offline=False), tmp_path, get=FakeGet({"oops": 1})) == 2
    assert "crowd:" in capsys.readouterr().err and not (tmp_path / "crowd" / "fng_daily.csv").exists()


# ---------------------------------------------------------------- a moment's mood: its UTC date (S-2)


@pytest.fixture
def index(tmp_path):
    crowd.write_cache(crowd.parse(payload()), tmp_path)
    return crowd.load_index(tmp_path)


def test_a_moment_gets_the_index_of_its_utc_date(index):
    assert len(index) == 7 and index.first == date(2018, 2, 1) and index.last == date(2026, 9, 23)
    assert index.latest() == crowd.Mood(date(2026, 9, 23), 71, "greed")
    assert index.on(datetime(2026, 9, 22, 23, 59, tzinfo=timezone.utc)).level == "extreme_greed"
    beijing = timezone(timedelta(hours=8))
    # 07:30 in Beijing on the 23rd is 23:30 UTC on the 22nd: the 22nd's index
    assert index.on(datetime(2026, 9, 23, 7, 30, tzinfo=beijing)) == crowd.Mood(date(2026, 9, 22), 78, "extreme_greed")
    new_york = timezone(timedelta(hours=-4))
    # 21:00 in New York on the 21st is 01:00 UTC on the 22nd
    assert index.on(datetime(2026, 9, 21, 21, 0, tzinfo=new_york)).value == 78
    assert index.on(datetime(2024, 10, 26, 12, tzinfo=timezone.utc)) is None  # the index has no such day
    with pytest.raises(ValueError):
        index.on(datetime(2026, 9, 23, 12))


def test_attach_marks_every_id_and_counts_the_ones_without(index):
    marks = crowd.attach(index, {
        "t1": datetime(2026, 9, 23, 3, tzinfo=timezone.utc),
        "t2": datetime(2024, 10, 26, 3, tzinfo=timezone.utc),
        "t3": datetime(2024, 10, 25, 23, tzinfo=timezone.utc),
        "t4": datetime(2019, 1, 1, tzinfo=timezone.utc),
    })
    assert [marks.moods[k].value if marks.moods[k] else None for k in ("t1", "t2", "t3", "t4")] == [71, None, 72, None]
    assert marks.missing == 2
