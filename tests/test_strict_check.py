"""The strict checker accepts the sample and catches what the ledger would reject."""

from __future__ import annotations

import json
from datetime import date

from ledger_mirror.strict_check import strict_check
from tests.conftest import SAMPLE


def load():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def test_sample_passes():
    assert strict_check(load(), today=date(2026, 9, 19)) == []


def test_envelope_and_root_keys():
    raw = load()
    raw["extra"] = 1
    assert any(p.startswith("backup:") for p in strict_check(raw))
    raw = load()
    del raw["ledgerData"]["feeRules"]
    assert any("feeRules" in p and "missing" in p for p in strict_check(raw))


def test_decimal_grammar_and_limits():
    raw = load()
    trade = raw["ledgerData"]["trades"][0]
    trade["quantity"] = "6.15E-7"
    assert any("trades[0].quantity" in p and "grammar" in p for p in strict_check(raw))
    trade["quantity"] = "0." + "1" * 19
    assert any("18 decimal places" in p for p in strict_check(raw))
    trade["quantity"] = "0.024"
    trade["fee"] = "-1"
    assert any("trades[0].fee" in p for p in strict_check(raw))


def test_trade_rules():
    raw = load()
    trade = raw["ledgerData"]["trades"][0]
    trade["totalValue"] = "1"
    assert any("differs from totalValue" in p for p in strict_check(raw))
    raw = load()
    trade = raw["ledgerData"]["trades"][0]
    trade["feeCurrency"] = trade["assetSymbol"]
    trade["fee"] = trade["quantity"]
    assert any("less than quantity" in p for p in strict_check(raw))
    raw = load()
    raw["ledgerData"]["trades"][0]["occurredAt"] = "2099-01-01T00:00:00Z"
    assert any("later than today" in p for p in strict_check(raw, today=date(2026, 9, 19)))
    raw = load()
    raw["ledgerData"]["trades"][0]["occurredAt"] = "2025-01-12T21:40:00+05:00"  # Asia/Shanghai is +08:00
    assert any("offset must match" in p for p in strict_check(raw))
    raw = load()
    raw["ledgerData"]["trades"][0]["feeRuleId"] = "nope"
    assert any("unknown fee rule" in p for p in strict_check(raw))
    raw = load()
    raw["ledgerData"]["trades"][1]["id"] = raw["ledgerData"]["trades"][0]["id"]
    assert any("duplicate id" in p for p in strict_check(raw))


def test_cli_reports_a_missing_file_in_one_line(tmp_path, capsys):
    from ledger_mirror.cli import main

    missing = tmp_path / "nope.json"
    assert main(["strict-check", str(missing)]) == 2
    captured = capsys.readouterr()
    assert captured.err.strip() == f"strict-check: file not found: {missing}"
    assert captured.out == ""


def test_holdings_replay_catches_an_oversized_sell():
    raw = load()
    sell = next(t for t in raw["ledgerData"]["trades"] if t["type"] == "sell")
    sell["quantity"] = "1000000"
    sell["totalValue"] = str(1000000 * float(sell["price"]))
    problems = strict_check(raw, today=date(2026, 9, 19))
    assert problems and all("holdings." in p or "totalValue" in p for p in problems)
