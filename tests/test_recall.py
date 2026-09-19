"""The recall sheet → notes_sources / excluded ids / gold."""

from __future__ import annotations

import json

import pytest

from ledger_mirror.cli import main
from ledger_mirror.recall import RecallSheetError, ingest_recall, is_forgot_only, parse_sheet
from tests.conftest import SAMPLE

HEADER = "| # | 挑选理由 | 本地时间 | 币 | 买/卖 | 当时的一句话 | 好坏 | 强弱 | 打算 | 理由类型 |"
SEP = "|---|---|---|---|---|---|---|---|---|---|"


def sheet(rows: list[str], ids: dict[int, str], extra_columns: str = "", extra_sep: str = "") -> str:
    lines = [
        "# 假清单",
        "",
        "| 时间 | 币 | 事 |",
        "|---|---|---|",
        "| 2025-01-01 | BTC | 一张要跳过的小表 |",
        "",
        HEADER[:-1] + extra_columns + "|",
        SEP[:-1] + extra_sep + "|",
        *rows,
        "",
        "## ids",
        *[f"- {n}: `{i}`" for n, i in ids.items()],
    ]
    return "\n".join(lines)


ROWS = [
    "| 1 | 排除（做任务） | 2025-01-12 | BTC | 买 | 做任务顺手买的 | — | — | — | — |",
    "| 2 | 平常的一笔 | 2025-01-20 | SOL | 买 | 不记得了 | 不记得 | 不记得 | 加仓 | 冲动 |",
    "| 3 | 追高时买 | 2025-02-03 | ETH | 买 | 群里说要涨，顺手加了点 | 正 | 平静 | 加仓 | 别人说的／冲动 |",
    "| 4 | 赚着卖 | 2025-02-25 | SOL | 卖 | 到目标了就卖 | 中 | — | 卖 | 计划 |",
    "| 5 | 亏着卖 | 2025-03-04 | ETH | 卖 |  | 负 | 平静 | 卖 | 计划 |",
]
IDS = {1: "trade-sample-001", 2: "trade-sample-002", 3: "trade-sample-004", 4: "trade-sample-005", 5: "trade-sample-006"}
KNOWN = {f"trade-sample-{n:03d}" for n in range(1, 52)}


def test_only_the_wide_table_is_parsed_and_ids_are_found():
    header, rows, ids = parse_sheet(sheet(ROWS, IDS))
    assert "挑选理由" in header and len(rows) == 5
    assert rows[0].number == "1" and rows[0].cell("当时的一句话") == "做任务顺手买的"
    assert ids == {str(k): v for k, v in IDS.items()}


def test_three_outputs_from_a_small_sheet():
    result = ingest_recall(sheet(ROWS, IDS), at_the_time={}, known_ids=KNOWN)
    assert result.excluded_ids == ["trade-sample-001"]
    # rows 2, 3, 4 have a sentence (row 1 is excluded, row 5 is blank)
    assert set(result.notes_sources) == {"trade-sample-002", "trade-sample-004", "trade-sample-005"}
    assert result.notes_sources["trade-sample-002"] == {"text": "不记得了", "source": "recalled"}
    assert result.notes_sources["trade-sample-004"]["source"] == "recalled"
    # row 2 says only "不记得了": in notes_sources, not in gold
    assert set(result.gold) == {"trade-sample-004", "trade-sample-005"}
    assert result.gold["trade-sample-004"] == {"valence": ["positive"], "arousal": ["calm"], "intent": ["add"], "reason": ["social", "gut"]}
    assert result.gold["trade-sample-005"] == {"valence": ["neutral", "unstated"], "intent": ["sell"], "reason": ["plan"]}
    assert result.counts["forgot_only"] == 1 and result.counts["with_sentence"] == 3
    assert result.counts["optional_columns"] == []


def test_multi_value_cells_and_journal_source():
    rows = ["| 3 | 笔记（周记） | 2025-02-03 | ETH | 买 | 群里说要涨，顺手加了点 | 正 | 平静 | 加仓 | 别人说的／冲动 |"]
    result = ingest_recall(sheet(rows, {3: "trade-sample-004"}), at_the_time={}, known_ids=KNOWN)
    assert result.notes_sources["trade-sample-004"]["source"] == "journal"
    assert result.gold["trade-sample-004"]["reason"] == ["social", "gut"]
    assert result.gold["trade-sample-004"]["arousal"] == ["calm"]


def test_optional_columns_are_mapped_when_present():
    rows = ["| 3 | 追高时买 | 2025-02-03 | ETH | 买 | 群里说要涨 | 正 | 平静 | 加仓 | 冲动 | 涨 | 周／月 |"]
    text = sheet(rows, {3: "trade-sample-004"}, extra_columns="| 预期 | 期限 ", extra_sep="|---|---")
    result = ingest_recall(text, at_the_time={}, known_ids=KNOWN)
    assert result.counts["optional_columns"] == ["预期", "期限"]
    assert result.gold["trade-sample-004"]["expectation"] == ["up"]
    assert result.gold["trade-sample-004"]["horizon"] == ["weeks", "months"]


def test_ledger_words_win_over_the_sheet():
    result = ingest_recall(sheet(ROWS, IDS), at_the_time={"trade-sample-004": "按计划止盈", "trade-sample-010": "定投"}, known_ids=KNOWN)
    assert result.notes_sources["trade-sample-004"] == {"text": "按计划止盈", "source": "at_the_time"}
    assert result.notes_sources["trade-sample-010"] == {"text": "定投", "source": "at_the_time"}
    assert "trade-sample-004" not in result.gold  # at_the_time rows are not answer-keyed
    assert result.counts["overlap"] == 1


def test_unknown_label_value_stops_with_counts_only():
    rows = ["| 3 | 追高时买 | 2025-02-03 | ETH | 买 | 一句话 | 正 | 激动 | 加仓 | 冲动 |"]
    with pytest.raises(RecallSheetError) as error:
        ingest_recall(sheet(rows, {3: "trade-sample-004"}), at_the_time={}, known_ids=KNOWN)
    assert "arousal='激动'×1" in str(error.value) and "一句话" not in str(error.value)


def test_missing_or_unknown_id_stops_with_the_row_number():
    with pytest.raises(RecallSheetError, match="row #3"):
        ingest_recall(sheet(ROWS[2:3], {}), at_the_time={}, known_ids=KNOWN)
    with pytest.raises(RecallSheetError, match="not in the export"):
        ingest_recall(sheet(ROWS[2:3], {3: "trade-nope"}), at_the_time={}, known_ids=KNOWN)


def test_forgot_only_detection():
    assert is_forgot_only("不记得了")
    assert is_forgot_only("不记得。")
    assert is_forgot_only("忘了")
    assert not is_forgot_only("不记得了，大概是看群里说的就买了")


def test_cli_writes_three_files_and_overwrites(tmp_path):
    path = tmp_path / "sheet.md"
    path.write_text(sheet(ROWS, IDS), encoding="utf-8")
    out = tmp_path / "out"
    assert main(["--data-dir", str(tmp_path), "ingest-recall", str(path), "--backup", str(SAMPLE), "--out", str(out)]) == 0
    notes = json.loads((out / "notes_sources.json").read_text(encoding="utf-8"))
    assert json.loads((out / "excluded_trade_ids.json").read_text(encoding="utf-8")) == ["trade-sample-001"]
    gold = json.loads((out / "gold.json").read_text(encoding="utf-8"))
    # the sample ledger has its own words on trade-sample-002 and 005 (not 004), so those become at_the_time
    assert notes["trade-sample-002"]["source"] == "at_the_time"
    assert notes["trade-sample-005"]["source"] == "at_the_time"
    assert notes["trade-sample-004"]["source"] == "recalled"
    assert "trade-sample-005" not in gold and "trade-sample-004" in gold
    assert sum(1 for v in notes.values() if v["source"] == "at_the_time") == 43
    assert main(["--data-dir", str(tmp_path), "ingest-recall", str(path), "--backup", str(SAMPLE), "--out", str(out)]) == 0  # rerun overwrites
