"""The demo ledger: scaled exactly, valid for the ledger, and behaviourally identical."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import pytest

from ledger_mirror.backup import parse_backup, trades_frame
from ledger_mirror.checkup import compare_checkups, compute_checkup
from ledger_mirror.cli import main
from ledger_mirror.decisions import mark_non_decisions
from ledger_mirror.demo_ledger import DemoLedgerError, decimal_str, make_demo, max_k, parse_k, remap_ids, scaled
from ledger_mirror.outcomes import ensure_candles, score_trades
from ledger_mirror.strict_check import strict_check
from tests.conftest import SAMPLE, utc

FAKE_K = Decimal("0.13")  # any test constant below the sample's limit; the real k is never written anywhere
NOW = utc(2026, 9, 19)


def load():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def test_k_and_decimal_formatting():
    assert parse_k("0.25") == Decimal("0.25") and parse_k("3") == Decimal(3)
    for bad in ("1e-3", "-1", "0", "0.1234567", "abc"):
        with pytest.raises(DemoLedgerError):
            parse_k(bad)
    assert decimal_str(Decimal("0.000000615")) == "0.000000615"  # never 6.15E-7
    assert decimal_str(Decimal("2.100000")) == "2.1" and decimal_str(Decimal("0")) == "0"
    value, cut = scaled("0." + "1" * 18, Decimal("0.5"))
    assert cut and len(decimal_str(value).split(".")[1]) <= 18
    assert scaled("0.024", Decimal("0.37")) == (Decimal("0.00888"), False)


def test_demo_is_scaled_exactly_and_keeps_shape():
    raw = load()
    notes = {"trade-sample-004": {"text": "定投", "source": "recalled"}, "trade-sample-001": {"text": "按计划定投", "source": "at_the_time"}}
    demo, id_map, report = make_demo(raw, FAKE_K, Decimal("10000"), notes, now=NOW)
    assert list(demo.keys()) == list(raw.keys()) and list(demo["ledgerData"].keys()) == list(raw["ledgerData"].keys())
    assert demo["ledgerData"]["schemaVersion"] == 5 and len(demo["ledgerData"]["trades"]) == len(raw["ledgerData"]["trades"])
    for old, new in zip(raw["ledgerData"]["trades"], demo["ledgerData"]["trades"]):
        assert Decimal(new["quantity"]) == Decimal(old["quantity"]) * FAKE_K
        assert Decimal(new["fee"]) == Decimal(old["fee"]) * FAKE_K
        assert abs(Decimal(new["totalValue"]) - Decimal(old["totalValue"]) * FAKE_K) <= Decimal("0.000000005")
        assert new["price"] == old["price"] and new["occurredAt"] == old["occurredAt"] and new["currency"] == old["currency"]
        assert "rawText" not in new and new["id"] == id_map[old["id"]] and new["id"].startswith("demo-trade-")
        assert new["createdAt"] == old["createdAt"]
    by_id = {t["id"]: t for t in demo["ledgerData"]["trades"]}
    assert by_id[id_map["trade-sample-004"]]["note"] == "定投"
    assert by_id[id_map["trade-sample-001"]]["note"] == "按计划定投"
    assert "note" not in by_id[id_map["trade-sample-002"]]
    assert report.notes_written == 2 and report.notes_by_source == {"recalled": 1, "at_the_time": 1}
    (deposit,) = demo["ledgerData"]["cashEvents"]
    assert deposit["type"] == "deposit" and deposit["amount"] == "10000" and deposit["timePrecision"] == "day"
    assert deposit["occurredAt"] == "2025-01-11" and report.deposit_date == "2025-01-11"  # first trade is 2025-01-12
    assert set(deposit) == {"id", "occurredAt", "timePrecision", "type", "currency", "amount", "createdAt", "updatedAt"}
    assert demo["ledgerData"]["assets"] == raw["ledgerData"]["assets"]
    assert demo["exportedAt"].endswith("Z") and "T" in demo["exportedAt"]


def test_demo_passes_the_strict_check_and_reads_back():
    demo, _, _ = make_demo(load(), FAKE_K, Decimal("10000"), now=NOW)
    assert strict_check(demo, today=date(2026, 9, 19)) == []
    backup = parse_backup(demo)
    assert len(backup.trades) == 51 and all(not t.has_raw_text for t in backup.trades)


def test_cash_must_stay_non_negative_and_max_k_is_the_limit():
    raw = load()
    limit = max_k(raw, Decimal("10000"))
    assert limit is not None and limit > 0
    make_demo(raw, limit, Decimal("10000"), now=NOW)  # at the limit: fine
    with pytest.raises(DemoLedgerError):
        make_demo(raw, limit * 2, Decimal("10000"), now=NOW)


def test_six_indicators_agree_between_original_and_demo(sample_backup, fake_store):
    raw = load()
    excluded = ["trade-sample-012", "trade-sample-036"]
    demo, id_map, _ = make_demo(raw, FAKE_K, Decimal("10000"), now=NOW)
    _, excluded_demo, _ = remap_ids(id_map, None, excluded, None)
    original_trades = mark_non_decisions(trades_frame(sample_backup), sample_backup.asset_transfers, excluded)
    demo_backup = parse_backup(demo)
    demo_trades = mark_non_decisions(trades_frame(demo_backup), demo_backup.asset_transfers, excluded_demo)
    markets = ensure_candles(sample_backup, original_trades, fake_store)
    left = compute_checkup(score_trades(original_trades, fake_store, markets, now=NOW), fake_store, markets, now=NOW)
    right = compute_checkup(score_trades(demo_trades, fake_store, markets, now=NOW), fake_store, markets, now=NOW)
    worst, bad = compare_checkups(left, right, rel_tol=0.0, abs_tol=1e-9)
    assert bad == [] and worst < 1e-9


def test_cli_make_demo_writes_five_files(tmp_path):
    out = tmp_path / "out"
    notes = tmp_path / "notes.json"
    notes.write_text(json.dumps({"trade-sample-004": {"text": "定投", "source": "recalled"}}), encoding="utf-8")
    gold = tmp_path / "gold.json"
    gold.write_text(json.dumps({"trade-sample-004": {"intent": ["buy"]}}), encoding="utf-8")
    excluded = tmp_path / "excluded.json"
    excluded.write_text(json.dumps(["trade-sample-012"]), encoding="utf-8")
    code = main(["--data-dir", str(tmp_path), "make-demo", str(SAMPLE), "--k", "0.13", "--notes", str(notes), "--gold", str(gold), "--exclude", str(excluded), "--out", str(out), "--no-verify"])
    assert code == 0
    assert (out / "demo-ledger-backup-v3.json").exists()
    id_map = json.loads((out / "id_map.json").read_text(encoding="utf-8"))
    assert json.loads((out / "gold_demo.json").read_text(encoding="utf-8")) == {id_map["trade-sample-004"]: {"intent": ["buy"]}}
    assert json.loads((out / "excluded_trade_ids_demo.json").read_text(encoding="utf-8")) == [id_map["trade-sample-012"]]
    assert json.loads((out / "notes_sources_demo.json").read_text(encoding="utf-8"))[id_map["trade-sample-004"]]["text"] == "定投"
    assert main(["strict-check", str(out / "demo-ledger-backup-v3.json")]) == 0
    assert main(["make-demo", str(SAMPLE), "--out", str(out), "--show-max-k"]) == 0
