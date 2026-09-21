"""Everything the three demo pages show, computed once and without Streamlit.

The pages only lay these results out. Every number on screen therefore comes
from the same code path as the command line: ``compute_checkup`` for the
check-up, ``mirror_table`` for the mirror, ``ExtractionPipeline`` +
``build_facts`` + ``Summarizer`` for a look. Nothing here writes a file, and
no column that could carry a quantity, a price or an amount reaches a page.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import httpx
import ollama
import pandas as pd

from ..backup import Backup, load_backup, trades_frame
from ..checkup import SMALL_SAMPLE, Indicator, compute_checkup, fmt_value
from ..decisions import load_excluded_ids, mark_non_decisions
from ..mirror import load_fields, mirror_table, quadrant_groups, silence_statistics, spoken
from ..outcomes import ensure_candles, score_trades
from ..prices import CandleStore, Provider
from ..recall import load_notes_sources
from ..schema import ALL_FIELDS, NoteFields

STATUS_OK = "ok"
STATUS_SMALL = "small sample"
STATUS_NONE = "not computable"
SCORE_HORIZONS = (7, 30, 90)
SOURCE_LABELS = {"at_the_time": "at the time", "recalled": "recalled", "journal": "journal"}
# No column whose name contains one of these may ever reach a page.
FORBIDDEN_COLUMN_WORDS = ("quantity", "total_value", "fee", "price", "cash", "amount")
OLLAMA_DOWN = "Ollama is not running on this machine. Start it with ollama serve and try again."


@dataclass
class TableBundle:
    """What ``mirror`` and ``look`` share: the scored trades and the mirror table."""

    scored: pd.DataFrame
    table: pd.DataFrame
    fields_by_id: dict[str, NoteFields]
    notes: dict[str, dict[str, str]]
    fields_note: str | None  # the line the command line prints when no extracted fields were found


def prepare_table(
    trades: pd.DataFrame,
    store: CandleStore,
    markets: dict[str, tuple[Provider, str]],
    fields_path: str | Path | None,
    notes_path: str | Path | None,
    now: datetime | None = None,
) -> TableBundle:
    """Score the trades and build the mirror table — the preparation ``mirror`` and ``look`` both need."""
    fields_by_id: dict[str, NoteFields] = {}
    fields_note = None
    if fields_path is not None and Path(fields_path).exists():
        fields_by_id = load_fields(fields_path)
    if not fields_by_id:
        fields_note = f"note: no extracted fields at {fields_path}; run `extract` first for the fields to appear"
    notes = load_notes_sources(notes_path)
    scored = score_trades(trades, store, markets, now=now)
    table = mirror_table(scored, fields_by_id, notes)
    return TableBundle(scored=scored, table=table, fields_by_id=fields_by_id, notes=notes, fields_note=fields_note)


def sentences_by_id(trades: pd.DataFrame, notes: dict[str, dict[str, str]] | None) -> dict[str, dict[str, str]]:
    """Every sentence the mirror has, keyed by trade id: ``notes_sources`` entries first,
    then the ledger's own words (``at_the_time``) for trades the notes do not cover."""
    merged = {str(k): {"text": v["text"], "source": v.get("source", "recalled")} for k, v in (notes or {}).items() if v.get("text")}
    for row in trades.itertuples():
        trade_id = str(row.trade_id)
        if trade_id not in merged and bool(getattr(row, "has_words", False)) and isinstance(getattr(row, "words", None), str):
            merged[trade_id] = {"text": row.words, "source": "at_the_time"}
    return merged


@dataclass
class DemoData:
    backup: Backup
    trades: pd.DataFrame  # every trade, non-decisions marked
    scored: pd.DataFrame  # the trades with their fixed-horizon scores
    table: pd.DataFrame  # the mirror table: decision trades only, with fields, source and scores
    indicators: dict[str, Indicator]
    notes: dict[str, dict[str, str]]  # trade id → {text, source}, ledger words included
    fields_by_id: dict[str, NoteFields]
    markets: dict[str, tuple[Provider, str]]
    offline_note: str | None
    fields_note: str | None
    now: datetime


def load_demo(
    backup: str | Path,
    data_dir: str | Path,
    notes: str | Path | None = None,
    exclude: str | Path | None = None,
    fields: str | Path | None = None,
    offline: bool = True,
    now: datetime | None = None,
    store: CandleStore | None = None,
) -> DemoData:
    """Read the backup once and compute everything the pages need. Reads only; never writes.

    ``store`` lets a test inject fake candles; the pages let ``load_demo``
    open the cache under ``data_dir``.
    """
    now = now or datetime.now(timezone.utc)
    loaded = load_backup(backup)
    trades = mark_non_decisions(trades_frame(loaded), loaded.asset_transfers, load_excluded_ids(exclude))
    store = store or CandleStore(data_dir, offline=offline)
    markets = ensure_candles(loaded, trades, store)
    bundle = prepare_table(trades, store, markets, fields_path=fields, notes_path=notes, now=now)
    indicators = compute_checkup(bundle.scored, store, markets, now=now)
    return DemoData(
        backup=loaded,
        trades=trades,
        scored=bundle.scored,
        table=bundle.table,
        indicators=indicators,
        notes=sentences_by_id(trades, bundle.notes),
        fields_by_id=bundle.fields_by_id,
        markets=markets,
        offline_note=store.offline_note() if store.offline else None,
        fields_note=bundle.fields_note,
        now=now,
    )


# ---------------------------------------------------------------- page 1 and 2 headlines

def headline_counts(data: DemoData, horizon: int = 30) -> dict:
    """The counts on top of the pages. Means are per trade over the trades whose score is due."""
    table = data.table
    noted = spoken(table)
    stats = silence_statistics(table, horizon)

    def weighted(label: str) -> tuple[float | None, int]:
        part = stats[stats["spoke"] == label] if not stats.empty else stats
        due = int(part["trades"].sum()) if len(part) else 0
        mean = float((part["mean_score"] * part["trades"]).sum() / due) if due else None
        return mean, due

    mean_words, due_words = weighted("with words")
    mean_silent, due_silent = weighted("silent")
    return {
        "decision_trades": int(len(table)),
        "with_words": int(len(noted)),
        "silent": int(len(table) - len(noted)),
        "months": int(data.indicators["A2"].n),
        f"mean_{horizon}d_with_words": mean_words,
        f"mean_{horizon}d_silent": mean_silent,
        f"due_{horizon}d_with_words": due_words,
        f"due_{horizon}d_silent": due_silent,
    }


# ---------------------------------------------------------------- page 1: the six cards

def _status(value_missing: bool, note: str, partial: bool = False) -> str:
    if value_missing:
        return STATUS_NONE
    if partial or SMALL_SAMPLE in (note or ""):
        return STATUS_SMALL
    return STATUS_OK


def _side(value: float | None, n: int, missing: str = "not enough") -> str:
    return f"{fmt_value(value) if value is not None else missing} (n={n})"


def checkup_cards(indicators: dict[str, Indicator]) -> list[dict]:
    """One dict per indicator: key, name, reading, subline, n, n_label, reference, status, note.
    Readings are formatted exactly as ``checkup_report`` formats them."""
    cards: list[dict] = []

    a1 = indicators["A1"]
    cards.append(
        {
            "key": "A1",
            "name": a1.name,
            "reading": fmt_value(a1.value),
            "subline": f"PGR − PLR · PGR {fmt_value(a1.details['pgr'])}, PLR {fmt_value(a1.details['plr'])}",
            "n": a1.n,
            "n_label": "sale days",
            "reference": a1.reference,
            "status": _status(a1.value is None, a1.note),
            "note": a1.note,
        }
    )

    a2 = indicators["A2"]
    cards.append(
        {
            "key": "A2",
            "name": a2.name,
            "reading": fmt_value(a2.value["barber_odean"]),
            "subline": f"Barber & Odean 2000 definition · month-end definition {fmt_value(a2.value['month_end'])}",
            "n": a2.n,
            "n_label": "months",
            "reference": a2.reference,
            "status": _status(a2.value["barber_odean"] is None, a2.note),
            "note": a2.note,
        }
    )

    a3 = indicators["A3"]
    if a3.value:
        reading = f"{a3.value['share_in_top_10pct']:.1%}"
        subline = (
            f"baseline {a3.value['baseline']:.0%} · 30-day mean of those {fmt_value(a3.value['mean_score_30d_top'])} "
            f"vs the rest {fmt_value(a3.value['mean_score_30d_rest'])}"
        )
    else:
        reading, subline = "—", "share of buys in the asset's top 10% of 24-hour moves"
    cards.append(
        {
            "key": "A3",
            "name": a3.name,
            "reading": reading,
            "subline": subline,
            "n": a3.n,
            "n_label": "buys",
            "reference": a3.reference,
            "status": _status(not a3.value, a3.note),
            "note": a3.note,
        }
    )

    a4 = indicators["A4"]
    loss, gain = a4.value["after_loss"], a4.value["after_gain"]
    n_loss, n_gain = a4.details["n_after_loss"], a4.details["n_after_gain"]
    cards.append(
        {
            "key": "A4",
            "name": a4.name,
            "reading": f"{_side(loss, n_loss)} · {_side(gain, n_gain)}",
            "subline": "next buy as a share of holdings · after a loss · after a gain",
            "n": a4.n,
            "n_label": "sells followed by a buy",
            "reference": a4.reference,
            "status": _status(loss is None and gain is None, a4.note, partial=(loss is None) != (gain is None)),
            "note": a4.note,
        }
    )

    a5 = indicators["A5"]
    cards.append(
        {
            "key": "A5",
            "name": a5.name,
            "reading": fmt_value(a5.value["share_extreme"]),
            "subline": f"baseline {fmt_value(a5.value['baseline'])} · sold the best or worst position",
            "n": a5.n,
            "n_label": "sells",
            "reference": a5.reference,
            "status": _status(a5.value["share_extreme"] is None, a5.note),
            "note": a5.note,
        }
    )

    a6 = indicators["A6"]
    any_sale, counts = a6.value["any_sale"], a6.details["any_sale"]
    cards.append(
        {
            "key": "A6",
            "name": a6.name,
            "reading": f"{_side(any_sale['after_gain'], counts['n_gain'], missing='—')} · {_side(any_sale['after_loss'], counts['n_loss'], missing='—')}",
            "subline": "bought back within 90 days, any sale · after a gain · after a loss",
            "n": a6.n,
            "n_label": "sells",
            "reference": a6.reference,
            "status": _status(any_sale["after_gain"] is None and any_sale["after_loss"] is None, a6.note),
            "note": a6.note,
        }
    )
    return cards


def checkup_details(indicators: dict[str, Indicator]) -> dict:
    """The Details card: A2 month by month, A6 in the liquidation definition, A1's four counts."""
    a1, a2, a6 = indicators["A1"], indicators["A2"], indicators["A6"]
    months = [
        {
            "month": row["month"],
            "turnover_barber_odean": row["turnover_barber_odean"],
            "turnover_month_end": row["turnover_month_end"],
            "unfinished": bool(row["unfinished"]),
        }
        for row in (a2.details or [])
    ]
    liquidation = a6.value["liquidation"]
    liquidation_counts = a6.details["liquidation"]
    return {
        "a2_months": months,
        "a6_liquidation": {
            "after_gain": liquidation["after_gain"],
            "after_loss": liquidation["after_loss"],
            "n_gain": liquidation_counts["n_gain"],
            "n_loss": liquidation_counts["n_loss"],
        },
        "a1_counts": {
            key: a1.details.get(key, 0)
            for key in ("realized_gains", "paper_gains", "realized_losses", "paper_losses")
        },
    }


# ---------------------------------------------------------------- page 2: the rows and the chart

def score_text(value: float | None) -> str:
    """``+3.4%`` / ``-0.7%``, or ``not yet`` when the horizon has not elapsed."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "not yet"
    return f"{value * 100:+.1f}%"


MIRROR_COLUMNS = ("trade_id", "date", "asset", "side", "source", "what_you_wrote", "valence", "arousal", "intent", "reason")
EXTRA_FIELD_COLUMNS = ("expectation", "horizon", "certainty", "self_control")


def mirror_rows(table: pd.DataFrame, notes: dict[str, dict[str, str]] | None, all_fields: bool = False) -> pd.DataFrame:
    """One row per trade with words, oldest first. No quantity, price or amount column, ever."""
    noted = spoken(table)
    rows = []
    for row in noted.itertuples():
        trade_id = str(row.trade_id)
        entry = (notes or {}).get(trade_id) or {}
        record = {
            "trade_id": trade_id,
            "date": str(row.occurred_at)[:10],
            "asset": row.asset_symbol,
            "side": "Buy" if row.type == "buy" else "Sell",
            "source": SOURCE_LABELS.get(row.source, row.source),
            "what_you_wrote": entry.get("text", ""),
            "valence": row.valence,
            "arousal": row.arousal,
            "intent": row.intent,
            "reason": row.reason,
        }
        if all_fields:
            for name in EXTRA_FIELD_COLUMNS:
                record[name] = getattr(row, name)
        for n in SCORE_HORIZONS:
            value = getattr(row, f"score_{n}d", math.nan)
            record[f"score_{n}d"] = math.nan if value is None else float(value)
            record[f"score_{n}d_text"] = score_text(value)
        rows.append(record)
    columns = list(MIRROR_COLUMNS) + (list(EXTRA_FIELD_COLUMNS) if all_fields else [])
    for n in SCORE_HORIZONS:
        columns += [f"score_{n}d", f"score_{n}d_text"]
    frame = pd.DataFrame(rows, columns=columns)
    frame = frame.sort_values("date", kind="stable").reset_index(drop=True)
    for column in frame.columns:
        assert not any(word in column for word in FORBIDDEN_COLUMN_WORDS), f"forbidden column {column!r}"
    return frame


def quadrant_frame(table: pd.DataFrame, horizon: int = 30) -> pd.DataFrame:
    """The four valence × arousal groups for the bar chart; ``hollow`` marks fewer than three trades."""
    groups, excluded = quadrant_groups(table, horizon)
    frame = pd.DataFrame(
        [
            {
                "label": f"{g['valence']} · {g['arousal']}",
                "valence": g["valence"],
                "arousal": g["arousal"],
                "n": int(g["n"]),
                "mean_score": math.nan if g["mean_score"] is None else float(g["mean_score"]),
                "hollow": bool(g["hollow"]),
            }
            for g in groups
        ]
    )
    frame.attrs["excluded"] = int(excluded)
    return frame


# ---------------------------------------------------------------- page 3: a look

@dataclass
class LookResult:
    fields: NoteFields
    field_rows: list[dict]  # eight rows: field, value, evidence ('' when unstated)
    fact_lines: list[str]
    paragraph: str  # the model's (or the template's) paragraph, without the disclaimer
    disclaimer: str
    source: str  # 'model' or 'template'
    seconds: float
    matched: int


@dataclass
class LookError:
    message: str
    detail: str = ""


def field_rows(fields: NoteFields) -> list[dict]:
    return [
        {
            "field": name,
            "value": fields.value_of(name),
            "evidence": (fields.evidence_for(name) or "") if fields.value_of(name) != "unstated" else "",
        }
        for name in ALL_FIELDS
    ]


def run_look(thought: str, table: pd.DataFrame, model_name: str | None = None, model=None) -> LookResult | LookError:
    """Layer 3 on one typed thought. Never raises for a missing Ollama: returns a ``LookError`` instead."""
    from ..agents.client import DEFAULT_MODEL, LocalModel
    from ..agents.pipeline import ExtractionPipeline
    from ..agents.summarizer import DISCLAIMER, Summarizer
    from ..look import build_facts, template_summary

    thought = (thought or "").strip()
    if not thought:
        return LookError("Write down what you are thinking first; the box is empty.")
    model = model or LocalModel(model=model_name or DEFAULT_MODEL)
    started = time.perf_counter()
    try:
        run = ExtractionPipeline(model).run(thought)
        facts = build_facts(run.fields, table)
        paragraph, source = Summarizer(model).run(facts.sheet(), template_summary(facts))
    except (ConnectionError, httpx.HTTPError, ollama.ResponseError) as error:
        return LookError(OLLAMA_DOWN, detail=str(error))
    seconds = time.perf_counter() - started
    body = paragraph[: -len(DISCLAIMER)].rstrip() if paragraph.endswith(DISCLAIMER) else paragraph
    return LookResult(
        fields=run.fields,
        field_rows=field_rows(run.fields),
        fact_lines=list(facts.lines),
        paragraph=body,
        disclaimer=DISCLAIMER,
        source=source,
        seconds=seconds,
        matched=int(len(facts.matched)),
    )
