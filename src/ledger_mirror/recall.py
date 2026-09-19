"""Read the trader's recall sheet: sentences with a source, an exclusion list,
and the answer key for the extractor.

The sheet is a Markdown file the trader wrote by hand. It holds one wide table
(the header contains 挑选理由) with one row per recalled trade, and, elsewhere
in the file, one line per row of the form ``- N: `trade_id```. Other tables in
the file are ignored. Columns are found by name, never by position, so the
trader can add columns (预期, 期限) later without breaking anything.

Three files come out, all written to ``--out`` (a private directory when the
sheet is real):

- ``notes_sources.json``: ``{trade_id: {"text": …, "source": …}}`` for every row
  with a sentence that is not excluded, plus the trades whose ledger note
  already holds the trader's own words (``source: at_the_time``). A row whose
  selection reason contains 笔记 is a journal sentence (``source: journal``);
  every other sheet row is ``recalled``. When a trade has words on both sides,
  the ledger's own words win.
- ``excluded_trade_ids.json``: ids whose selection reason contains 排除.
- ``gold.json``: ``{trade_id: {field: [allowed values…]}}`` in the format of
  ``samples/sample_note_labels.json``, for recalled / journal rows whose
  sentence is more than "I don't remember".

Nothing in this module prints a sentence. Summaries are counts only.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SHEET_MARKER = "挑选理由"
SENTENCE_COLUMN = "当时的一句话"
NUMBER_COLUMN = "#"
EXCLUDE_MARK = "排除"
JOURNAL_MARK = "笔记"
FORGOT_MARK = "不记得"

EMPTY_CELLS = ("", "—", "-", "–", "—–")
SPLIT_PATTERN = re.compile(r"[／/]")
ID_LINE = re.compile(r"^-\s*(\d+)\s*[:：]\s*`([^`]+)`")

# Column header → field name, and cell value → allowed values.
COLUMN_FIELDS: dict[str, str] = {
    "好坏": "valence",
    "强弱": "arousal",
    "打算": "intent",
    "理由类型": "reason",
    "预期": "expectation",
    "期限": "horizon",
}
VALUE_MAP: dict[str, dict[str, list[str]]] = {
    "valence": {"正": ["positive"], "中": ["neutral", "unstated"], "负": ["negative"]},
    "arousal": {"平静": ["calm"], "上头": ["activated"]},
    "intent": {"买": ["buy"], "加仓": ["add"], "卖": ["sell"], "减仓": ["reduce"], "拿着": ["hold"], "等": ["wait"]},
    "reason": {
        "计划": ["plan"],
        "消息": ["news"],
        "技术面": ["technical"],
        "别人说的": ["social"],
        "冲动": ["gut"],
        "要用钱": ["cash_need"],
    },
    "expectation": {"涨": ["up"], "跌": ["down"], "不确定": ["unsure"]},
    "horizon": {"日内": ["intraday"], "天": ["days"], "周": ["weeks"], "月": ["months"], "年": ["years"]},
}

# A sentence that only says "I don't remember" (after stripping punctuation).
FORGOT_PHRASES = {"不记得", "不记得了", "记不得", "记不得了", "记不清", "记不清了", "忘了", "忘记了", "想不起来", "想不起来了"}
PUNCTUATION = re.compile(r"[\s，。、！？!?,.;:；：…~～\-—–（）()\[\]【】\"'“”‘’]+")


class RecallSheetError(ValueError):
    """The sheet cannot be read without guessing; the message says what to fix."""


@dataclass
class SheetRow:
    line_no: int
    number: str
    cells: dict[str, str]

    def cell(self, name: str) -> str:
        return self.cells.get(name, "").strip()


@dataclass
class RecallResult:
    notes_sources: dict[str, dict[str, str]]
    excluded_ids: list[str]
    gold: dict[str, dict[str, list[str]]]
    counts: dict[str, Any] = field(default_factory=dict)

    def write(self, out_dir: str | Path) -> dict[str, Path]:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = {
            "notes_sources": out / "notes_sources.json",
            "excluded_trade_ids": out / "excluded_trade_ids.json",
            "gold": out / "gold.json",
        }
        paths["notes_sources"].write_text(json.dumps(self.notes_sources, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        paths["excluded_trade_ids"].write_text(json.dumps(self.excluded_ids, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        paths["gold"].write_text(json.dumps(self.gold, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return paths

    def summary(self) -> str:
        c = self.counts
        lines = [
            f"Sheet rows: {c['rows']} (columns: {c['columns']}; optional columns present: {', '.join(c['optional_columns']) or 'none'})",
            f"  with a sentence: {c['with_sentence']}, excluded: {c['excluded']}, forgot-only sentences: {c['forgot_only']}",
            f"notes_sources: {len(self.notes_sources)} "
            f"(recalled {c['source_counts'].get('recalled', 0)}, journal {c['source_counts'].get('journal', 0)}, "
            f"at_the_time {c['source_counts'].get('at_the_time', 0)}; both sides had words on {c['overlap']} trade(s), ledger words kept)",
            f"excluded_trade_ids: {len(self.excluded_ids)}",
            f"gold: {len(self.gold)} trade(s); answers per field: "
            + ", ".join(f"{name} {n}" for name, n in c["gold_per_field"].items()),
        ]
        if c.get("gold_value_counts"):
            lines.append("  answer values: " + "; ".join(f"{k}: {v}" for k, v in c["gold_value_counts"].items()))
        return "\n".join(lines)


def _split_row(line: str) -> list[str]:
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    return [cell.strip() for cell in body.split("|")]


def _is_separator(cells: list[str]) -> bool:
    return all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells if cell) and any(cells)


def parse_sheet(text: str) -> tuple[list[str], list[SheetRow], dict[str, str]]:
    """The wide table (header names, rows) and the number → trade id map."""
    lines = text.splitlines()
    header: list[str] | None = None
    rows: list[SheetRow] = []
    in_table = False
    for index, line in enumerate(lines, start=1):
        stripped = line.strip()
        if header is None:
            if stripped.startswith("|") and SHEET_MARKER in stripped:
                header = _split_row(stripped)
                in_table = True
            continue
        if not in_table:
            continue
        if not stripped.startswith("|"):
            in_table = False
            continue
        cells = _split_row(stripped)
        if _is_separator(cells):
            continue
        if len(cells) != len(header):
            raise RecallSheetError(f"line {index}: {len(cells)} cells but the header has {len(header)} columns")
        row_cells = dict(zip(header, cells))
        rows.append(SheetRow(line_no=index, number=row_cells.get(NUMBER_COLUMN, "").strip(), cells=row_cells))
    if header is None:
        raise RecallSheetError(f"no table whose header contains {SHEET_MARKER!r}")
    ids: dict[str, str] = {}
    for line in lines:
        match = ID_LINE.match(line.strip())
        if match:
            ids[match.group(1)] = match.group(2).strip()
    return header, rows, ids


def is_empty_cell(value: str) -> bool:
    return value.strip() in EMPTY_CELLS


def is_forgot_only(sentence: str) -> bool:
    core = PUNCTUATION.sub("", sentence)
    return core in FORGOT_PHRASES or (len(core) <= 6 and any(p in core for p in ("不记得", "记不清", "记不得", "忘了")))


def map_cell(field_name: str, raw: str, unknown: dict[tuple[str, str], int]) -> list[str] | None:
    """Allowed values for one label cell; None when the cell is empty or 不记得."""
    if is_empty_cell(raw) or FORGOT_MARK in raw:
        return None
    allowed: list[str] = []
    for part in SPLIT_PATTERN.split(raw):
        token = part.strip()
        if not token:
            continue
        mapped = VALUE_MAP[field_name].get(token)
        if mapped is None:
            unknown[(field_name, token)] = unknown.get((field_name, token), 0) + 1
            continue
        for value in mapped:
            if value not in allowed:
                allowed.append(value)
    return allowed or None


def ingest_recall(sheet_text: str, at_the_time: dict[str, str], known_ids: set[str]) -> RecallResult:
    """Turn the sheet into the three outputs.

    ``at_the_time``: trade id → the trader's own words already in the ledger.
    ``known_ids``: every trade id in the export (a sheet id outside it is an error).
    """
    header, rows, ids = parse_sheet(sheet_text)
    present_columns = {name: field_name for name, field_name in COLUMN_FIELDS.items() if name in header}
    if SENTENCE_COLUMN not in header:
        raise RecallSheetError(f"the sheet has no {SENTENCE_COLUMN!r} column")

    notes: dict[str, dict[str, str]] = {}
    excluded: list[str] = []
    gold: dict[str, dict[str, list[str]]] = {}
    unknown: dict[tuple[str, str], int] = {}
    counts: dict[str, Any] = {
        "rows": len(rows),
        "columns": len(header),
        "optional_columns": [name for name in ("预期", "期限") if name in header],
        "with_sentence": 0,
        "excluded": 0,
        "forgot_only": 0,
        "source_counts": {},
        "overlap": 0,
        "gold_per_field": {},
        "gold_value_counts": {},
    }
    seen_ids: set[str] = set()
    for row in rows:
        trade_id = ids.get(row.number)
        if not trade_id:
            raise RecallSheetError(f"line {row.line_no}: row #{row.number or '?'} has no `- N: `trade_id`` line")
        if trade_id not in known_ids:
            raise RecallSheetError(f"line {row.line_no}: row #{row.number}: its trade id is not in the export")
        if trade_id in seen_ids:
            raise RecallSheetError(f"line {row.line_no}: row #{row.number}: trade id used twice")
        seen_ids.add(trade_id)

        reason_text = row.cell(SHEET_MARKER)
        if EXCLUDE_MARK in reason_text:
            excluded.append(trade_id)
            counts["excluded"] += 1
            continue
        sentence = row.cell(SENTENCE_COLUMN)
        if is_empty_cell(sentence):
            continue
        counts["with_sentence"] += 1
        source = "journal" if JOURNAL_MARK in reason_text else "recalled"
        notes[trade_id] = {"text": sentence, "source": source}
        if is_forgot_only(sentence):
            counts["forgot_only"] += 1
            continue
        answers: dict[str, list[str]] = {}
        for column, field_name in present_columns.items():
            allowed = map_cell(field_name, row.cell(column), unknown)
            if allowed:
                answers[field_name] = allowed
        if answers:
            gold[trade_id] = answers

    if unknown:
        listing = ", ".join(f"{field_name}={token!r}×{n}" for (field_name, token), n in sorted(unknown.items()))
        raise RecallSheetError(f"label values outside the mapping table: {listing}")

    for trade_id, text in at_the_time.items():
        if trade_id in notes:
            counts["overlap"] += 1
            gold.pop(trade_id, None)
        notes[trade_id] = {"text": text, "source": "at_the_time"}

    for entry in notes.values():
        counts["source_counts"][entry["source"]] = counts["source_counts"].get(entry["source"], 0) + 1
    per_field: dict[str, int] = {}
    value_counts: dict[str, int] = {}
    for answers in gold.values():
        for field_name, allowed in answers.items():
            per_field[field_name] = per_field.get(field_name, 0) + 1
            key = f"{field_name}={'/'.join(allowed)}"
            value_counts[key] = value_counts.get(key, 0) + 1
    counts["gold_per_field"] = dict(sorted(per_field.items()))
    counts["gold_value_counts"] = dict(sorted(value_counts.items()))
    return RecallResult(notes_sources=notes, excluded_ids=excluded, gold=gold, counts=counts)


def load_notes_sources(path: str | Path | None) -> dict[str, dict[str, str]]:
    if path is None:
        return {}
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path} must hold an object of trade_id -> {{text, source}}")
    return {str(k): {"text": str(v["text"]), "source": str(v.get("source", "recalled"))} for k, v in raw.items()}
