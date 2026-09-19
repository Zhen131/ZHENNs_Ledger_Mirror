"""Human-text recognition and the real-data guard."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from ledger_mirror.coverage import compute_coverage, coverage_report
from ledger_mirror.guard import RealDataInsideRepoError, check_real_data_paths
from ledger_mirror.words import add_words_columns, human_text, is_machine_text
from tests.conftest import make_trades, utc

TEMPLATE = "完全成交现货买入 0.01 BTC，按该委托的账单余额变动合并"
SENTENCE = "又跌了，心里发慌，但按纪律不动。"


def _trade(note=None, raw_text=None):
    return SimpleNamespace(note=note, raw_text=raw_text)


def test_template_sentences_are_machine_text():
    assert human_text(_trade(raw_text=TEMPLATE)) is None
    assert human_text(_trade(note="按委托合并的记录")) is None
    assert human_text(_trade(raw_text="Structured ledger entry for order 1")) is None
    assert human_text(_trade(note="替代原手工录入")) is None
    assert human_text(_trade(note="", raw_text="   ")) is None
    assert human_text(_trade()) is None


def test_real_sentence_is_returned_as_is():
    assert human_text(_trade(raw_text=SENTENCE)) == SENTENCE
    assert human_text(_trade(note=" 定投 ")) == " 定投 "


def test_note_wins_when_both_columns_are_human():
    assert human_text(_trade(note="定投", raw_text=SENTENCE)) == "定投"
    assert human_text(_trade(note=TEMPLATE, raw_text=SENTENCE)) == SENTENCE


def test_json_blob_is_machine_text():
    blob = json.dumps({"orderId": 1, "side": "BUY"})
    assert human_text(_trade(raw_text=blob)) is None
    assert human_text(_trade(raw_text="  " + blob + "  ")) is None
    assert not is_machine_text("{not json, a human wrote a brace")


def test_trades_frame_has_words_columns(sample_trades):
    assert {"words", "has_words", "fee_currency"} <= set(sample_trades.columns)
    assert int(sample_trades["has_words"].sum()) == 43  # 39 rawText + 4 notes, all fictional
    assert set(sample_trades["fee_currency"]) == {"USDT"}
    coverage = compute_coverage(sample_trades)
    assert coverage.with_words == 43 and coverage.with_raw_text == 39
    assert "With words" in coverage_report(coverage)


def test_add_words_columns_on_a_plain_frame():
    frame = make_trades([("t1", utc(2026, 1, 1), "buy", "BTC", 1, 1.0)])
    frame.loc[0, "raw_text"] = TEMPLATE
    assert not add_words_columns(frame)["has_words"].iloc[0]
    frame.loc[0, "note"] = SENTENCE
    assert add_words_columns(frame)["words"].iloc[0] == SENTENCE


def test_real_export_refuses_a_data_dir_inside_the_repo(tmp_path):
    root = tmp_path / "repo"
    (root / "data").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    real = tmp_path / "ledger-backup-v3-20260101.json"
    with pytest.raises(RealDataInsideRepoError):
        check_real_data_paths(real, [root / "data"], root=root)
    with pytest.raises(RealDataInsideRepoError):
        check_real_data_paths(real, [tmp_path / "private", root / "data" / "out.json"], root=root)
    check_real_data_paths(real, [tmp_path / "private", None], root=root)  # outside: fine
    check_real_data_paths(root / "samples" / "sample_backup.json", [root / "data"], root=root)  # not a real export
