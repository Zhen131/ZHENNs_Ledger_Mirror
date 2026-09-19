"""Which sentences `extract` reads: the ledger's own words, overridden or extended by notes_sources.json."""

from __future__ import annotations

from ledger_mirror.cli import main, sentences_to_extract
from tests.conftest import SAMPLE, make_trades, utc


def test_ledger_words_are_read_and_notes_override_or_add(sample_trades):
    plain = sentences_to_extract(sample_trades)
    assert len(plain) == 43 and all(source == "at_the_time" for _, _, source in plain)
    assert ("trade-sample-003", "定投", "at_the_time") in plain  # a note-only trade counts too
    notes = {
        "trade-sample-002": {"text": "回忆补写的一句", "source": "recalled"},
        "trade-sample-004": {"text": "本来沉默的一笔", "source": "journal"},
    }
    merged = sentences_to_extract(sample_trades, notes)
    by_id = {trade_id: (text, source) for trade_id, text, source in merged}
    assert len(merged) == 44
    assert by_id["trade-sample-002"] == ("回忆补写的一句", "recalled")
    assert by_id["trade-sample-004"] == ("本来沉默的一笔", "journal")
    assert by_id["trade-sample-001"] == ("按计划定投，不看价格。", "at_the_time")
    order = [trade_id for trade_id, _, _ in merged]
    assert order.index("trade-sample-004") < order.index("trade-sample-005")  # trade order kept


def test_a_note_for_an_unknown_trade_is_still_read():
    trades = make_trades([("t1", utc(2026, 1, 1), "buy", "BTC", 1, 1.0)])
    rows = sentences_to_extract(trades, {"ghost": {"text": "一句话", "source": "recalled"}})
    assert rows == [("ghost", "一句话", "recalled")]


def test_extract_with_nothing_to_read_exits_cleanly(tmp_path, capsys):
    trades = make_trades([("t1", utc(2026, 1, 1), "buy", "BTC", 1, 1.0)])
    assert sentences_to_extract(trades) == []
    # the CLI on a backup whose trades carry only template text: print and return 0 without touching the model
    import json

    raw = json.loads(SAMPLE.read_text(encoding="utf-8"))
    for trade in raw["ledgerData"]["trades"]:
        trade.pop("note", None)
        trade["rawText"] = "完全成交现货买入，按该委托的账单余额变动合并"
    path = tmp_path / "silent_backup.json"
    path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    assert main(["--data-dir", str(tmp_path), "extract", str(path)]) == 0
    assert "没有可评的句子" in capsys.readouterr().out
