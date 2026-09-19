"""Non-decision trades: marked, counted, never dropped."""

from __future__ import annotations

import json
from datetime import timedelta

import pandas as pd
import pytest

from ledger_mirror.decisions import (
    count_day_precision_pairs,
    decisions_only,
    load_excluded_ids,
    mark_non_decisions,
    non_decision_summary,
)
from tests.conftest import make_trades, utc


def _five_trades():
    t0 = utc(2026, 3, 1, 10, 0)
    rows = [
        ("task_buy", t0, "buy", "ABC", 10, 1.0),
        ("task_sell", t0 + timedelta(minutes=5), "sell", "ABC", 10, 1.01),
        ("slow_buy", utc(2026, 3, 2, 10, 0), "buy", "DEF", 10, 1.0),
        ("slow_sell", utc(2026, 3, 2, 12, 0), "sell", "DEF", 10, 1.0),
        ("day_buy", utc(2026, 3, 3, 12, 0), "buy", "GHI", 10, 1.0),
        ("day_sell", utc(2026, 3, 3, 12, 0), "sell", "GHI", 10, 1.0),
        ("gift_sell", utc(2026, 3, 4, 10, 0), "sell", "AIR", 5, 2.0),
        ("normal_buy", utc(2026, 3, 5, 10, 0), "buy", "BTC", 1, 100.0),
        ("normal_sell", utc(2026, 4, 5, 10, 0), "sell", "BTC", 1, 120.0),
    ]
    frame = make_trades(rows)
    frame.loc[frame["trade_id"].isin(["day_buy", "day_sell"]), "time_precision"] = "day"
    return frame


def test_non_decision_reasons():
    transfers = [{"assetSymbol": "AIR", "category": "gain", "reason": "airdrop"}]
    marked = mark_non_decisions(_five_trades(), transfers)
    by_id = marked.set_index("trade_id")["non_decision_reason"]
    assert by_id["task_buy"] == "task_roundtrip" and by_id["task_sell"] == "task_roundtrip"
    assert pd.isna(by_id["slow_buy"]) and pd.isna(by_id["slow_sell"])  # 2 hours apart
    assert pd.isna(by_id["day_buy"]) and pd.isna(by_id["day_sell"])  # day precision: not marked
    assert by_id["gift_sell"] == "gifted_asset"
    assert pd.isna(by_id["normal_buy"]) and pd.isna(by_id["normal_sell"])
    assert count_day_precision_pairs(marked) == 1
    summary = non_decision_summary(marked).set_index("reason")["trades"]
    assert summary["task_roundtrip"] == 2 and summary["gifted_asset"] == 1
    assert summary["no_cost_basis"] == 0 and summary["any (distinct trades)"] == 3
    assert summary["day-precision pairs not marked"] == 1


def test_sell_without_any_basis_and_recall_exclusion():
    marked = mark_non_decisions(_five_trades(), transfers=[], excluded_ids=["normal_buy", "task_buy"])
    by_id = marked.set_index("trade_id")["non_decision_reason"]
    assert by_id["gift_sell"] == "no_cost_basis"  # no gain transfer this time
    assert by_id["normal_buy"] == "recall_excluded"
    assert by_id["task_buy"] == "task_roundtrip+recall_excluded"
    summary = non_decision_summary(marked).set_index("reason")["trades"]
    assert summary["recall_excluded"] == 2 and summary["task_roundtrip"] == 2


def test_task_roundtrip_respects_quantity_slack():
    t0 = utc(2026, 3, 1, 10, 0)
    frame = make_trades(
        [
            ("old_buy", utc(2026, 1, 1), "buy", "ABC", 100, 1.0),
            ("small_buy", t0, "buy", "ABC", 10, 1.0),
            ("big_sell", t0 + timedelta(minutes=3), "sell", "ABC", 50, 1.0),  # sells an old position
        ]
    )
    marked = mark_non_decisions(frame)
    assert not marked["non_decision"].any()


def test_marking_never_drops_rows_or_changes_holdings():
    frame = _five_trades()
    marked = mark_non_decisions(frame, [{"assetSymbol": "AIR", "category": "gain"}])
    assert len(marked) == len(frame)
    assert list(marked["trade_id"]) == list(frame["trade_id"])
    assert marked["quantity"].sum() == frame["quantity"].sum()
    held = marked.groupby("asset_symbol").apply(
        lambda g: (g.loc[g["type"] == "buy", "quantity"].sum() - g.loc[g["type"] == "sell", "quantity"].sum()),
        include_groups=False,
    )
    held_before = frame.groupby("asset_symbol").apply(
        lambda g: (g.loc[g["type"] == "buy", "quantity"].sum() - g.loc[g["type"] == "sell", "quantity"].sum()),
        include_groups=False,
    )
    assert held.equals(held_before)
    assert len(decisions_only(marked)) == len(frame) - 3


def test_excluded_ids_file(tmp_path):
    path = tmp_path / "excluded_trade_ids.json"
    path.write_text(json.dumps(["a", "b"]), encoding="utf-8")
    assert load_excluded_ids(path) == {"a", "b"}
    assert load_excluded_ids(None) == set()
    path.write_text(json.dumps({"a": 1}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_excluded_ids(path)
