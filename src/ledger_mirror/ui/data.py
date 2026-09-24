"""Everything the three demo pages show, computed once and without Streamlit.

The pages only lay these results out. Every number on screen therefore comes
from the same code path as the command line: ``compute_checkup`` for the
check-up, ``mirror_table`` for the mirror, ``ExtractionPipeline`` +
``build_facts`` + ``Summarizer`` for a look. Nothing here writes a file, and
no column that could carry a quantity or an amount reaches a page. The one
price a page shows is page 3's (53B): each similar moment's price, so the
chart can say where on the K-line you were — a trade's own price, a diary
entry's hour close.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import httpx
import ollama
import pandas as pd

from ..backup import Backup, load_backup, trades_frame
from ..checkup import SMALL_SAMPLE, Indicator, compute_checkup, fmt_value
from ..crowd import CrowdIndex, CrowdMarks, attach, load_index
from ..decisions import load_excluded_ids, mark_non_decisions
from ..i18n import DEFAULT_LANGUAGE, EN, text, translator, value_label
from ..mirror import load_fields, mirror_table, quadrant_groups, silence_statistics, spoken
from ..outcomes import ensure_candles, score_trades
from ..prices import HOUR_MS, CandleStore, Provider, to_ms
from ..recall import load_notes_sources
from ..schema import ALL_FIELDS, NoteFields
from ..verdict import LOOK_HORIZONS

STATUS_OK = "ok"
STATUS_SMALL = "small sample"
STATUS_NONE = "not computable"
SCORE_HORIZONS = (7, 30, 90)
SOURCE_KEYS = ("at_the_time", "recalled", "journal")  # the machine values of ``source``; ``i18n`` holds their labels
# No column whose name contains one of these may ever reach a page.
FORBIDDEN_COLUMN_WORDS = ("quantity", "total_value", "fee", "price", "cash", "amount")
OLLAMA_DOWN = EN["look.error.ollama_down"]  # the English sentence; ``run_look`` picks the interface language's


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
    horizons: tuple[int, ...] = SCORE_HORIZONS,
) -> TableBundle:
    """Score the trades and build the mirror table — the preparation ``mirror`` and ``look`` both need.
    ``horizons`` are the table's score columns: 7, 30, 90 for ``mirror``; ``look`` and the pages take ``LOOK_HORIZONS``."""
    fields_by_id: dict[str, NoteFields] = {}
    fields_note = None
    if fields_path is not None and Path(fields_path).exists():
        fields_by_id = load_fields(fields_path)
    if not fields_by_id:
        fields_note = f"note: no extracted fields at {fields_path}; run `extract` first for the fields to appear"
    notes = load_notes_sources(notes_path)
    scored = score_trades(trades, store, markets, now=now)
    table = mirror_table(scored, fields_by_id, notes, horizons=horizons)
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
class MomentLookup:
    """What page 3's similar moments need beyond the look table (53B S-0): when each one happened (UTC),
    at what price, in which words. A trade's price is its own; a diary entry's is its hour's close."""

    trades: dict[str, tuple[datetime, float]]  # trade id → (moment UTC, the trade's price)
    words: dict[str, str]  # trade id → the sentence the trade carries
    journal: dict[str, tuple[datetime, float | None, str]] = field(default_factory=dict)  # diary id → (moment UTC, that hour's close, the sentence)

    def trades_at(self) -> dict[str, datetime]:
        return {key: at for key, (at, _) in self.trades.items()}


@dataclass
class DemoData:
    backup: Backup
    trades: pd.DataFrame  # every trade, non-decisions marked
    scored: pd.DataFrame  # the trades with their fixed-horizon scores
    table: pd.DataFrame  # the mirror table: decision trades only, with fields, source and scores at LOOK_HORIZONS
    indicators: dict[str, Indicator]
    notes: dict[str, dict[str, str]]  # trade id → {text, source}, ledger words included
    fields_by_id: dict[str, NoteFields]
    markets: dict[str, tuple[Provider, str]]
    offline_note: str | None
    fields_note: str | None
    now: datetime
    journal: pd.DataFrame | None = None  # the diary's table (``journal.journal_table``); None when no diary was given
    lookup: MomentLookup | None = None  # page 3's similar moments: when, at what price, in which words
    store: CandleStore | None = None  # the hourly candles the K-line chart on page 3 draws
    chart_markets: dict[str, tuple[Provider, str]] = field(default_factory=dict)  # the trades' markets and the diary's
    crowd: CrowdIndex | None = None  # the crowd's mood from <data-dir>/crowd/ (54B); None when there is no cache
    crowd_trades: CrowdMarks | None = None  # every trade's mood by its UTC date; None without a cache
    crowd_journal: CrowdMarks | None = None  # every diary entry's; None without a cache or without a diary


def load_demo(
    backup: str | Path,
    data_dir: str | Path,
    notes: str | Path | None = None,
    exclude: str | Path | None = None,
    fields: str | Path | None = None,
    offline: bool = True,
    now: datetime | None = None,
    store: CandleStore | None = None,
    journal: str | Path | None = None,
    journal_fields: str | Path | None = None,
) -> DemoData:
    """Read the backup once and compute everything the pages need. Reads only; never writes.

    ``store`` lets a test inject fake candles; the pages let ``load_demo``
    open the cache under ``data_dir``. ``journal`` (and its ``journal_fields``)
    is the diary, scored on the same candles; without it nothing changes.
    The crowd's mood is read from ``<data_dir>/crowd/`` when that cache exists;
    without it nothing changes either. It is attached to the trades and the
    diary by UTC date and never enters the look (54B).
    """
    now = now or datetime.now(timezone.utc)
    loaded = load_backup(backup)
    trades = mark_non_decisions(trades_frame(loaded), loaded.asset_transfers, load_excluded_ids(exclude))
    store = store or CandleStore(data_dir, offline=offline)
    markets = ensure_candles(loaded, trades, store)
    bundle = prepare_table(trades, store, markets, fields_path=fields, notes_path=notes, now=now, horizons=LOOK_HORIZONS)
    indicators = compute_checkup(bundle.scored, store, markets, now=now)
    diary = None
    notes_by_id = sentences_by_id(trades, bundle.notes)
    lookup = MomentLookup(
        trades={str(row.trade_id): (row.moment_utc, float(row.price)) for row in trades.itertuples()},
        words={trade_id: entry["text"] for trade_id, entry in notes_by_id.items()},
    )
    chart_markets = dict(markets)
    if journal is not None:
        from ..journal import DEFAULT_ASSET, journal_markets, journal_table, load_journal, load_journal_fields

        entries = load_journal(journal)
        diary_fields = load_journal_fields(journal_fields) if journal_fields is not None else {}
        diary_markets = journal_markets(loaded, entries, store)
        diary = journal_table(entries, diary_fields, store, diary_markets, now=now)
        chart_markets = {**diary_markets, **markets}  # an asset only the diary names still gets its chart
        closes = HourCloses(store)
        lookup.journal = {
            entry.id: (entry.moment_utc, closes.at(diary_markets.get(entry.asset or DEFAULT_ASSET), entry.moment_utc), entry.text)
            for entry in entries
        }
    crowd = load_index(data_dir)
    crowd_trades = attach(crowd, lookup.trades_at()) if crowd is not None else None
    crowd_journal = attach(crowd, {key: at for key, (at, _, _) in lookup.journal.items()}) if crowd is not None and diary is not None else None
    return DemoData(
        backup=loaded,
        trades=trades,
        scored=bundle.scored,
        table=bundle.table,
        indicators=indicators,
        notes=notes_by_id,
        fields_by_id=bundle.fields_by_id,
        markets=markets,
        offline_note=store.offline_note() if store.offline else None,
        fields_note=bundle.fields_note,
        now=now,
        journal=diary,
        lookup=lookup,
        store=store,
        chart_markets=chart_markets,
        crowd=crowd,
        crowd_trades=crowd_trades,
        crowd_journal=crowd_journal,
    )


class HourCloses:
    """The close of the hourly candle containing a moment — the price a diary entry is scored from
    (``journal.journal_table`` reads the same candle). One dictionary per market, built on first use."""

    def __init__(self, store: CandleStore) -> None:
        self.store = store
        self.closes: dict[tuple[Provider, str], dict[int, float]] = {}

    def at(self, market: tuple[Provider, str] | None, moment: datetime) -> float | None:
        if market is None:
            return None
        if market not in self.closes:
            frame = self.store.load(*market)
            self.closes[market] = dict(zip(frame["open_time_ms"].astype("int64"), frame["close"].astype(float))) if not frame.empty else {}
        ms = to_ms(moment)
        return self.closes[market].get(ms - ms % HOUR_MS)


SIMULATED_PREFIX = "simulated-"  # the simulated ledgers' backups are named simulated-ledger-backup-v3.json


def is_simulated(backup: str | Path, flag: bool = False) -> bool:
    """True when the banner belongs on every page: the backup's name says it is simulated, or ``--simulated`` was given.
    The sample and the demo ledger are not simulated (the demo is your own ledger, masked)."""
    return flag or Path(backup).name.startswith(SIMULATED_PREFIX)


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


def _side(value: float | None, n: int, missing: str) -> str:
    return f"{fmt_value(value) if value is not None else missing} (n={n})"


def checkup_cards(indicators: dict[str, Indicator], language: str = DEFAULT_LANGUAGE) -> list[dict]:
    """One dict per indicator: key, name, reading, subline, n, n_label, reference, status, note; and since 57B
    question, academic, plain, how, read, n_line (the card said plainly).
    Readings are formatted exactly as ``checkup_report`` formats them; the words come from the i18n table."""
    t = translator(language)
    cards: list[dict] = []

    a1 = indicators["A1"]
    cards.append(
        {
            "key": "A1",
            "name": t("indicator.A1.name"),
            "reading": fmt_value(a1.value),
            "subline": t("indicator.A1.subline", pgr=fmt_value(a1.details["pgr"]), plr=fmt_value(a1.details["plr"])),
            "n": a1.n,
            "n_label": t("indicator.A1.n_label"),
            "reference": a1.reference,
            "status": _status(a1.value is None, a1.note),
            "note": a1.note,
        }
    )

    a2 = indicators["A2"]
    cards.append(
        {
            "key": "A2",
            "name": t("indicator.A2.name"),
            "reading": fmt_value(a2.value["barber_odean"]),
            "subline": t("indicator.A2.subline", month_end=fmt_value(a2.value["month_end"])),
            "n": a2.n,
            "n_label": t("indicator.A2.n_label"),
            "reference": a2.reference,
            "status": _status(a2.value["barber_odean"] is None, a2.note),
            "note": a2.note,
        }
    )

    a3 = indicators["A3"]
    if a3.value:
        reading = f"{a3.value['share_in_top_10pct']:.1%}"
        subline = t(
            "indicator.A3.subline",
            baseline=f"{a3.value['baseline']:.0%}",
            top=fmt_value(a3.value["mean_score_30d_top"]),
            rest=fmt_value(a3.value["mean_score_30d_rest"]),
        )
    else:
        reading, subline = "—", t("indicator.A3.subline_none")
    cards.append(
        {
            "key": "A3",
            "name": t("indicator.A3.name"),
            "reading": reading,
            "subline": subline,
            "n": a3.n,
            "n_label": t("indicator.A3.n_label"),
            "reference": a3.reference,
            "status": _status(not a3.value, a3.note),
            "note": a3.note,
        }
    )

    a4 = indicators["A4"]
    loss, gain = a4.value["after_loss"], a4.value["after_gain"]
    n_loss, n_gain = a4.details["n_after_loss"], a4.details["n_after_gain"]
    not_enough = t("indicator.not_enough")
    cards.append(
        {
            "key": "A4",
            "name": t("indicator.A4.name"),
            "reading": f"{_side(loss, n_loss, not_enough)} · {_side(gain, n_gain, not_enough)}",
            "subline": t("indicator.A4.subline"),
            "n": a4.n,
            "n_label": t("indicator.A4.n_label"),
            "reference": a4.reference,
            "status": _status(loss is None and gain is None, a4.note, partial=(loss is None) != (gain is None)),
            "note": a4.note,
        }
    )

    a5 = indicators["A5"]
    cards.append(
        {
            "key": "A5",
            "name": t("indicator.A5.name"),
            "reading": fmt_value(a5.value["share_extreme"]),
            "subline": t("indicator.A5.subline", baseline=fmt_value(a5.value["baseline"])),
            "n": a5.n,
            "n_label": t("indicator.A5.n_label"),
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
            "name": t("indicator.A6.name"),
            "reading": f"{_side(any_sale['after_gain'], counts['n_gain'], missing='—')} · {_side(any_sale['after_loss'], counts['n_loss'], missing='—')}",
            "subline": t("indicator.A6.subline"),
            "n": a6.n,
            "n_label": t("indicator.A6.n_label"),
            "reference": a6.reference,
            "status": _status(any_sale["after_gain"] is None and any_sale["after_loss"] is None, a6.note),
            "note": a6.note,
        }
    )
    # 57B S-5: each card also says it plainly — a question for a title, the academic name in small print, a reading
    # in everyday words made only of the card's own numbers; behind the ⓘ the old subline (how it is worked out)
    # and how to read it. Nothing new is computed.
    for card in cards:
        key = card["key"]
        card.update(
            question=t(f"indicator.{key}.question"),
            academic=t("indicator.academic", name=card["name"]),
            plain=t("indicator.plain.none") if card["status"] == STATUS_NONE else _plain_reading(key, indicators[key], t),
            how=card["subline"],
            read=t(f"indicator.{key}.read"),
            n_line=t("indicator.n_line", n=card["n"], label=card["n_label"]),
        )
    return cards


def _share(value: float | None) -> str:
    """A share or a ratio as the card prints it, without the plus sign a share never needs: +0.289 → 0.289."""
    shown = fmt_value(value)
    return shown[1:] if shown.startswith("+") else shown


def _plain_reading(key: str, indicator: Indicator, t) -> str:
    """The card's reading in everyday words, from the numbers the card already shows (57B S-5)."""
    value, details = indicator.value, indicator.details
    if key == "A1":
        return t("indicator.A1.plain", pgr=_share(details["pgr"]), plr=_share(details["plr"]))
    if key == "A2":
        return t("indicator.A2.plain", value=_share(value["barber_odean"]))
    if key == "A3":
        return t("indicator.A3.plain", share=f"{value['share_in_top_10pct']:.1%}", top=fmt_value(value["mean_score_30d_top"]), rest=fmt_value(value["mean_score_30d_rest"]))
    if key == "A4":
        def side(share: float | None, n: int) -> str:
            return t("indicator.A4.side", value=_share(share) if share is not None else t("indicator.not_enough"), n=n)

        return t("indicator.A4.plain", loss=side(value["after_loss"], details["n_after_loss"]), gain=side(value["after_gain"], details["n_after_gain"]))
    if key == "A5":
        return t("indicator.A5.plain", share=_share(value["share_extreme"]), baseline=_share(value["baseline"]))
    any_sale, counts = value["any_sale"], details["any_sale"]
    return t(
        "indicator.A6.plain",
        gain=t("indicator.A6.side", value=_share(any_sale["after_gain"]), n=counts["n_gain"]),
        loss=t("indicator.A6.side", value=_share(any_sale["after_loss"]), n=counts["n_loss"]),
    )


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

def score_text(value: float | None, language: str = DEFAULT_LANGUAGE) -> str:
    """``+3.4%`` / ``-0.7%``, or the language's ``not yet`` when the horizon has not elapsed."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return text(language, "score.not_yet")
    return f"{value * 100:+.1f}%"


# ``type`` and ``source_key`` are machine values (``buy``/``sell``; ``at_the_time``/``recalled``/``journal``);
# ``side`` and ``source`` are their labels in the interface language.
MIRROR_COLUMNS = ("trade_id", "date", "asset", "type", "side", "source_key", "source", "what_you_wrote", "valence", "arousal", "intent", "reason")
EXTRA_FIELD_COLUMNS = ("expectation", "horizon", "certainty", "self_control")


def trade_moments(trades: pd.DataFrame) -> dict[str, datetime]:
    """Trade id → the trade's moment (UTC): what ``mirror_rows`` orders the table by."""
    return dict(zip(trades["trade_id"].astype(str), trades["moment_utc"]))


def mirror_rows(
    table: pd.DataFrame, notes: dict[str, dict[str, str]] | None, all_fields: bool = False, language: str = DEFAULT_LANGUAGE,
    moments: dict[str, datetime] | None = None,
) -> pd.DataFrame:
    """One row per trade with words, newest first (57B S-2): by the trade's moment in ``moments`` (``trade_moments``),
    the latest on top, trades of the same moment by id, so the order never changes between runs. Without ``moments``
    the table's own order stands for the moment (``trades_frame`` sorted the trades by it). No quantity, price or
    amount column, ever."""
    t = translator(language)
    noted = spoken(table)
    rows = []
    for row in noted.itertuples():
        trade_id = str(row.trade_id)
        entry = (notes or {}).get(trade_id) or {}
        trade_type = "buy" if row.type == "buy" else "sell"
        record = {
            "trade_id": trade_id,
            "date": str(row.occurred_at)[:10],
            "asset": row.asset_symbol,
            "type": trade_type,
            "side": t(f"side.{trade_type}"),
            "source_key": row.source,
            "source": t(f"source.{row.source}") if row.source in SOURCE_KEYS else row.source,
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
            record[f"score_{n}d_text"] = score_text(value, language)
        rows.append(record)
    columns = list(MIRROR_COLUMNS) + (list(EXTRA_FIELD_COLUMNS) if all_fields else [])
    for n in SCORE_HORIZONS:
        columns += [f"score_{n}d", f"score_{n}d_text"]
    frame = pd.DataFrame(rows, columns=columns)
    when = [moments[trade_id] for trade_id in frame["trade_id"]] if moments is not None else list(range(len(frame)))
    order = sorted(range(len(frame)), key=lambda i: frame.at[i, "trade_id"])  # ties by id: sorted by id first, then stably by moment
    order = sorted(order, key=lambda i: when[i], reverse=True)
    frame = frame.iloc[order].reset_index(drop=True)
    for column in frame.columns:
        assert not any(word in column for word in FORBIDDEN_COLUMN_WORDS), f"forbidden column {column!r}"
    return frame


TABLE_PAGE_SIZE = 20  # rows of page 2's table on screen at a time (57B S-2)


def table_page(rows: pd.DataFrame, page: int, size: int = TABLE_PAGE_SIZE) -> tuple[pd.DataFrame, int, int]:
    """The rows of one page of the table, the page (brought within 1 … pages) and how many pages there are.
    Every page holds ``size`` rows but the last, which holds the rest; an empty table is one empty page."""
    pages = max(1, math.ceil(len(rows) / size))
    page = min(max(int(page), 1), pages)
    return rows.iloc[(page - 1) * size: page * size], page, pages


def quadrant_frame(table: pd.DataFrame, horizon: int = 30, language: str = DEFAULT_LANGUAGE) -> pd.DataFrame:
    """The four valence × arousal groups for the bar chart; ``hollow`` marks fewer than three trades.
    ``label`` is in the interface language; ``valence`` and ``arousal`` stay machine values."""
    groups, excluded = quadrant_groups(table, horizon)
    frame = pd.DataFrame(
        [
            {
                "label": f"{value_label(language, 'valence', g['valence'])} · {value_label(language, 'arousal', g['arousal'])}",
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


def quadrant_names(frame: pd.DataFrame, language: str = DEFAULT_LANGUAGE) -> list[str]:
    """The four groups of ``quadrant_frame`` in plain words (57B S-3), in its order: ``Upbeat and excited``, …
    The chart's axis shows these; ``label`` (valence · arousal) stays in its tooltip."""
    return [text(language, f"mirror.quadrants.group.{valence}.{arousal}") for valence, arousal in zip(frame["valence"], frame["arousal"])]


# ---------------------------------------------------------------- page 2: the crowd's mood × your trades (54B S-4)

CROWD_HORIZON = 30  # the score the two crowd cards count
CROWD_ROWS = (*("extreme_fear", "fear", "neutral", "greed", "extreme_greed"), "usual", "missing")


def crowd_rows(table: pd.DataFrame, marks: CrowdMarks, kind: str, horizon: int = CROWD_HORIZON) -> list[dict]:
    """One row per level of the crowd on the trade's UTC day, then all your trades of ``kind`` ("usual"), then the
    ones whose day the index lacks ("missing"): how many, how many due at ``horizon``, how many of those right
    (score above zero), their mean score. Counts only — no verdict, no light. The five levels and "missing"
    add up to "usual"."""
    mine = table[table["type"] == kind]
    levels = [getattr(marks.moods.get(str(key)), "level", None) for key in mine["trade_id"]]
    column = f"score_{horizon}d"

    def row(key: str, mask) -> dict:
        part = mine[mask]
        due = part[column].dropna().astype(float) if column in part else pd.Series(dtype=float)
        return {
            "row": key,
            "n": int(len(part)),
            "due": int(len(due)),
            "right": int((due > 0).sum()),
            "share": float((due > 0).mean()) if len(due) else None,
            "mean": float(due.mean()) if len(due) else None,
        }

    level_of = pd.Series(levels, index=mine.index, dtype=object)
    rows = [row(level, level_of == level) for level in CROWD_ROWS[:5]]
    rows.append(row("usual", pd.Series(True, index=mine.index)))
    rows.append(row("missing", level_of.isna()))
    return rows


# ---------------------------------------------------------------- page 3: a look

MOMENT_KINDS = ("buy", "sell", "journal_buy", "journal_sell", "journal_none")  # ``i18n`` holds their labels: moment.kind.<kind>
OUTCOMES = ("right", "wrong", "not_due", "no_direction")  # at the light's horizon; labels: moment.outcome.<outcome>


@dataclass
class Moment:
    """One similar moment, a row of page 3's list and a mark on its chart."""

    id: str
    at: datetime  # UTC
    asset: str
    kind: str  # one of MOMENT_KINDS
    price: float | None  # a trade's own price; a diary entry's hour close (None when the cache has no such hour)
    words: str
    score: float | None  # at the light's horizon; None when not due yet or without a direction
    outcome: str  # one of OUTCOMES


@dataclass
class Moments:
    """The similar moments of one look, newest first: the trades, and the diary's when a diary was given."""

    days: int  # the light's horizon, the one ``score`` and ``outcome`` are read at
    trades: list[Moment]
    journal: list[Moment] | None = None


def outcome_of(score: float | None, directed: bool = True) -> str:
    """Right when the score is above zero (as the facts count it), wrong otherwise; not due when there is no score."""
    if not directed:
        return "no_direction"
    if score is None or (isinstance(score, float) and math.isnan(score)):
        return "not_due"
    return "right" if score > 0 else "wrong"


def _score(value) -> float | None:
    return None if value is None or (isinstance(value, float) and math.isnan(value)) else float(value)


def similar_moments(look, lookup: MomentLookup) -> Moments:
    """The rows behind page 3's list and chart, from ``look.facts.matched`` (and the diary's), newest first."""
    column = f"score_{look.days}d"
    trades = []
    for row in look.facts.matched.itertuples():
        trade_id = str(row.trade_id)
        at, price = lookup.trades[trade_id]
        score = _score(getattr(row, column, None))
        trades.append(Moment(trade_id, at, str(row.asset_symbol), str(row.type), price, lookup.words.get(trade_id, ""), score, outcome_of(score)))
    journal = None
    if look.journal is not None:
        journal = []
        for row in look.journal.facts.matched.itertuples():
            entry_id = str(row.trade_id)
            at, close, words = lookup.journal[entry_id]
            directed = row.type in ("buy", "sell")
            score = _score(getattr(row, column, None)) if directed else None
            journal.append(Moment(entry_id, at, str(row.asset_symbol), f"journal_{row.type}", close, words, score, outcome_of(score, directed)))
        journal.sort(key=lambda moment: moment.at, reverse=True)
    trades.sort(key=lambda moment: moment.at, reverse=True)
    return Moments(days=look.days, trades=trades, journal=journal)


# ---------------------------------------------------------------- page 3 said plainly (55B S-3 to S-5): the numbers the small tables show


@dataclass
class KindNumbers:
    """One type among the similar ones (a buy or a sell; for the diary, the lean): how many, how many too recent
    to score at all, and at every scored horizon with at least one due the counts (``look.HorizonFacts``)."""

    kind: str
    n: int
    too_recent: int
    horizons: dict = field(default_factory=dict)  # days → HorizonFacts, the look table's horizons (1 to 120 days)


@dataclass
class Block:
    """The trades' similar ones — or the diary's — as page 3's small tables show them. Counted from the same
    matches as the facts card; with fewer than ``min_group`` matches only their dates are shown."""

    matched: int
    dates: list[str]
    fields: str  # what they were found by, as the old facts line writes it (``valence=positive, …``) in the page's language
    min_group: int
    kinds: dict[str, KindNumbers]  # "buy" / "sell" among the matches; empty below ``min_group``
    lights: dict  # per type: ``verdict.Light`` at the light's horizon
    main: str  # the type whose light is the main one
    neither: int = 0  # the diary only: similar entries that lean neither way


def block_of(facts, lights: dict, main: str, language: str = DEFAULT_LANGUAGE, neither: int = 0) -> Block:
    """``look.Facts`` and its lights, counted for the small tables: per type, every horizon the table carries."""
    from ..look import _horizon_facts, _pairs

    kinds = {}
    if len(facts.matched) >= facts.min_group:
        for kind, type_facts in facts.by_type.items():
            rows = facts.matched[facts.matched["type"] == kind]
            horizons = {}
            for days in LOOK_HORIZONS:
                numbers = _horizon_facts(rows[f"score_{days}d"]) if f"score_{days}d" in rows else None
                if numbers is not None:
                    horizons[days] = numbers
            kinds[kind] = KindNumbers(kind=kind, n=type_facts.n, too_recent=type_facts.too_recent, horizons=horizons)
    return Block(
        matched=int(len(facts.matched)), dates=facts.dates() if not facts.matched.empty else [],
        fields=_pairs(facts, facts.matched_on, language), min_group=facts.min_group, kinds=kinds, lights=lights, main=main, neither=neither,
    )


# ---------------------------------------------------------------- page 3 at every horizon (56B S-1): computed once, a click only picks one


@dataclass
class View:
    """Page 3 at one horizon: the trades' lights and small tables, the diary's, the similar moments' scores and
    right or wrong at those days. All five are computed when the look is made; switching never computes."""

    days: int
    block: Block  # the trades' small tables, with the lights at ``days``
    journal_block: Block | None = None  # the diary's at ``days``; None without a diary
    moments: Moments | None = None  # the similar moments scored at ``days``; None without a lookup

    @property
    def light(self):
        return self.block.lights[self.block.main]

    @property
    def journal_light(self):
        return self.journal_block.lights[self.journal_block.main] if self.journal_block is not None else None


def views_of(look, table: pd.DataFrame, journal: pd.DataFrame | None, lookup: MomentLookup | None, language: str = DEFAULT_LANGUAGE) -> dict[int, View]:
    """One ``View`` per horizon the look table scores (``LOOK_HORIZONS``), with the functions the look itself uses,
    only called with other days: ``lights_for`` for the trades, ``build_journal`` for the diary, ``similar_moments``
    for the list and the chart. The same seed every time: the same thought gets the same light at every horizon."""
    from dataclasses import replace

    from ..journal import build_journal
    from ..verdict import lights_for

    views = {}
    for days in LOOK_HORIZONS:
        block = block_of(look.facts, lights_for(look.facts.matched, table, days), look.main, language)
        diary = build_journal(look.facts.now, journal, days) if journal is not None else None
        journal_block = block_of(diary.facts, diary.lights, diary.main, language, diary.neither) if diary is not None else None
        moments = similar_moments(replace(look, days=days, journal=diary), lookup) if lookup is not None else None
        views[days] = View(days=days, block=block, journal_block=journal_block, moments=moments)
    return views


@dataclass
class LookResult:
    fields: NoteFields
    field_rows: list[dict]  # eight rows: field, value, evidence ('' when unstated)
    fact_lines: list[str]  # the facts card: the old lines, then the light's
    paragraph: str  # the model's (or the template's) paragraph, without the disclaimer
    disclaimer: str
    source: str  # 'model' or 'template'
    seconds: float
    matched: int
    journal_lines: list[str] | None = None  # the diary's block; None when no diary was given
    light: object | None = None  # ``verdict.Light``: the main light (level, kind, days)
    journal_light: object | None = None  # the diary's main light; None when no diary was given
    moments: Moments | None = None  # the similar moments' rows (53B S-0); None when ``run_look`` was given no lookup
    stated: dict[str, str] = field(default_factory=dict)  # 55B S-3: the fields the thought states that similar ones are looked for by
    matched_on: list[str] = field(default_factory=list)  # the ones the similar trades were found by; the others were left out to find any
    said: str | None = None  # the horizon the thought states (it only picks the light's days); None when it states none
    block: Block | None = None  # 55B S-5: the trades' small tables
    journal_block: Block | None = None  # the diary's; None when no diary was given
    views: dict = field(default_factory=dict)  # 56B S-1: days → ``View`` for every horizon; the light's own is the default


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


def run_look(
    thought: str, table: pd.DataFrame, model_name: str | None = None, model=None, language: str = DEFAULT_LANGUAGE, journal: pd.DataFrame | None = None,
    lookup: MomentLookup | None = None,
) -> LookResult | LookError:
    """Layer 3 on one typed thought. Never raises for a missing Ollama: returns a ``LookError`` instead.
    ``journal`` is the diary's table; without it the result is exactly what it was before the diary existed.
    ``lookup`` (``DemoData.lookup``) adds the similar moments' rows; without it ``moments`` stays None."""
    from ..agents.client import DEFAULT_MODEL, LocalModel
    from ..agents.pipeline import ExtractionPipeline
    from ..agents.summarizer import Summarizer, disclaimer
    from ..look import build_look, look_template

    thought = (thought or "").strip()
    if not thought:
        return LookError(text(language, "look.error.empty"))
    model = model or LocalModel(model=model_name or DEFAULT_MODEL)
    started = time.perf_counter()
    try:
        run = ExtractionPipeline(model).run(thought)
        look = build_look(run.fields, table, journal)  # the sheet the model reads is English whatever the interface language
        paragraph, source = Summarizer(model).run(look.model_sheet(), look_template(look, language), language)  # 55B S-1
    except (ConnectionError, httpx.HTTPError, ollama.ResponseError) as error:
        return LookError(text(language, "look.error.ollama_down"), detail=str(error))
    seconds = time.perf_counter() - started
    closing = disclaimer(language)
    body = paragraph[: -len(closing)].rstrip() if paragraph.endswith(closing) else paragraph
    return LookResult(
        fields=run.fields,
        field_rows=field_rows(run.fields),
        fact_lines=look.trade_lines(language),
        paragraph=body,
        disclaimer=closing,
        source=source,
        seconds=seconds,
        matched=int(len(look.facts.matched)),
        journal_lines=look.journal_lines(language) if journal is not None else None,
        light=look.light,
        journal_light=look.journal.light if look.journal is not None else None,
        moments=similar_moments(look, lookup) if lookup is not None else None,
        stated=dict(look.facts.stated),
        matched_on=list(look.facts.matched_on),
        said=look.said,
        block=block_of(look.facts, look.lights, look.main, language),
        journal_block=block_of(look.journal.facts, look.journal.lights, look.journal.main, language, look.journal.neither) if look.journal is not None else None,
        views=views_of(look, table, journal, lookup, language),
    )
