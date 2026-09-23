"""The diary: sentences written without placing an order (50A D-3, 52B S-4).

Two files, both written outside the mirror (the mirror only reads them):

- ``journal.jsonl``: one entry per line, ``{"id": "j-0001", "at": "…+08:00",
  "asset": "BTC" or null, "text": "…"}``;
- ``journal_fields.jsonl``: the extractor's fields for each entry, the same
  line format as ``notes_fields.jsonl`` with the id under ``entry_id`` and
  ``source`` = ``journal``.

**Score**: from the close of the hourly candle containing ``at`` to the close
of the candle containing ``at`` + N days (``move_N``); an entry without an
asset is measured on BTC. The candles are the trades' (Binance ``XXXUSDT``,
cached under the data directory; ``--offline`` reads the cache only).

**Direction**, from the extracted fields: intent buy or add → taken as a buy,
score = move; sell or reduce → a sell, score = −move; hold, wait or unstated →
the expectation decides (up → buy, down → sell); anything else has no
direction: its score stays empty, only the move is kept, and it enters no
usual.

The diary is its own table, never mixed with the trades: its rows are found
with ``find_similar`` on their own, it has its own usual and its own light.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from .backup import Backup
from .i18n import DEFAULT_LANGUAGE, translator
from .look import Facts, HorizonFacts, _horizon_facts, _pairs, _pct, build_facts, light_lines
from .mirror import FIELD_COLUMNS
from .outcomes import ensure_candles
from .prices import HOUR_MS, CandleStore, Provider, to_ms
from .schema import NoteFields
from .verdict import KINDS, LOOK_HORIZONS, Light, lights_for, main_kind

JOURNAL_SOURCE = "journal"
DEFAULT_ASSET = "BTC"  # an entry about no asset in particular is measured on BTC (D-3b)
NO_DIRECTION = "none"
JOURNAL_HORIZONS = (7, 30, 90)  # "had you acted on them" at these, plus the light's own when it is 1 or 120


class JournalError(ValueError):
    """A diary file that cannot be read as the format says."""


@dataclass
class JournalEntry:
    id: str
    at: str  # as written, with its offset
    moment_utc: datetime
    asset: str | None
    text: str


def _moment(entry_id: str, at: object) -> datetime:
    try:
        moment = datetime.fromisoformat(str(at))
    except ValueError:
        raise JournalError(f"journal entry {entry_id}: 'at' is not an ISO time: {at!r}") from None
    if moment.tzinfo is None:
        raise JournalError(f"journal entry {entry_id}: 'at' has no offset: {at!r}")
    return moment.astimezone(timezone.utc)


def load_journal(path: str | Path) -> list[JournalEntry]:
    """Read ``journal.jsonl``: every entry, in file order."""
    entries = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        record = json.loads(line)
        if not isinstance(record, dict) or not all(key in record for key in ("id", "at", "asset", "text")):
            raise JournalError(f"{path}, line {number}: expected id, at, asset and text")
        asset = record["asset"]
        entries.append(
            JournalEntry(id=str(record["id"]), at=str(record["at"]), moment_utc=_moment(record["id"], record["at"]),
                         asset=None if asset in (None, "") else str(asset), text=str(record["text"]))
        )
    return entries


def load_journal_fields(path: str | Path) -> dict[str, NoteFields]:
    """Read ``journal_fields.jsonl``: entry id → fields."""
    result: dict[str, NoteFields] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        result[str(record["entry_id"])] = NoteFields.model_validate(record["fields"])
    return result


def direction_of(fields: NoteFields | None) -> str:
    """``buy``, ``sell`` or ``none`` (no direction), from the extracted fields."""
    if fields is None:
        return NO_DIRECTION
    intent = fields.value_of("intent")
    if intent in ("buy", "add"):
        return "buy"
    if intent in ("sell", "reduce"):
        return "sell"
    if intent in ("hold", "wait", "unstated"):
        expectation = fields.value_of("expectation")
        if expectation == "up":
            return "buy"
        if expectation == "down":
            return "sell"
    return NO_DIRECTION


def entries_frame(entries: list[JournalEntry]) -> pd.DataFrame:
    """The moments and the assets they are measured on, as ``ensure_candles`` reads them."""
    return pd.DataFrame(
        {"moment_utc": [e.moment_utc for e in entries], "asset_symbol": [e.asset or DEFAULT_ASSET for e in entries]},
        columns=["moment_utc", "asset_symbol"],
    )


def journal_markets(backup: Backup, entries: list[JournalEntry], store: CandleStore) -> dict[str, tuple[Provider, str]]:
    """Fetch (or reuse) the candles the diary needs, exactly as for the trades."""
    return ensure_candles(backup, entries_frame(entries), store, horizons=LOOK_HORIZONS) if entries else {}


def journal_table(
    entries: list[JournalEntry],
    fields_by_id: dict[str, NoteFields],
    store: CandleStore,
    markets: dict[str, tuple[Provider, str]],
    horizons: tuple[int, ...] = LOOK_HORIZONS,
    now: datetime | None = None,
) -> pd.DataFrame:
    """One row per diary entry; the columns line up with the mirror table's (the id sits under
    ``trade_id``; ``type`` is the direction: buy, sell or none), plus ``move_N`` per horizon."""
    now = now or datetime.now(timezone.utc)
    closes: dict[tuple[Provider, str], dict[int, float]] = {}
    latest: dict[tuple[Provider, str], datetime | None] = {}

    def close(market: tuple[Provider, str], moment: datetime) -> float | None:
        if market not in closes:
            frame = store.load(*market)
            closes[market] = dict(zip(frame["open_time_ms"].astype("int64"), frame["close"].astype(float))) if not frame.empty else {}
            latest[market] = store.latest_open(*market)
        ms = to_ms(moment)
        return closes[market].get(ms - ms % HOUR_MS)

    rows = []
    for entry in entries:
        asset = entry.asset or DEFAULT_ASSET
        market = markets[asset]
        fields = fields_by_id.get(entry.id)
        direction = direction_of(fields)
        record = {
            "trade_id": entry.id,
            "occurred_at": entry.at,
            "asset_symbol": asset,
            "asset_given": entry.asset is not None,
            "type": direction,
            "source": JOURNAL_SOURCE,
            "has_words": True,
        }
        for name in FIELD_COLUMNS:
            record[name] = "silent" if fields is None else fields.value_of(name)
        base = close(market, entry.moment_utc)
        sign = {"buy": 1.0, "sell": -1.0}.get(direction)
        for n in horizons:
            target = entry.moment_utc + timedelta(days=n)
            last = latest[market]
            later = close(market, target) if target <= now and last is not None and target <= last + timedelta(hours=1) else None
            move = (later - base) / base if later is not None and base else math.nan
            record[f"move_{n}d"] = move
            record[f"score_{n}d"] = sign * move if sign is not None else math.nan
        rows.append(record)
    columns = ["trade_id", "occurred_at", "asset_symbol", "asset_given", "type", "source", "has_words", *FIELD_COLUMNS]
    columns += [f"score_{n}d" for n in horizons] + [f"move_{n}d" for n in horizons]
    return pd.DataFrame(rows, columns=columns)


# ---------------------------------------------------------------- the diary's block on page 3


@dataclass
class JournalFacts:
    facts: Facts  # the similar diary entries, counted as ``build_facts`` counts trades
    days: int  # the light's horizon (the same as the trades')
    lights: dict[str, Light] = field(default_factory=dict)
    main: str = "buy"
    neither: int = 0  # similar entries with no direction
    neither_move: HorizonFacts | None = None  # their moves at the light's horizon (right = rose)

    @property
    def light(self) -> Light:
        return self.lights[self.main]

    def shown(self) -> list[str]:
        present = set(self.facts.matched["type"]) if not self.facts.matched.empty else set()
        return [kind for kind in KINDS if kind in present or kind == self.main]


def build_journal(now: NoteFields, table: pd.DataFrame, days: int) -> JournalFacts:
    """The diary looked at on its own: similar entries, "had you acted on them", its usual and its light."""
    horizons = tuple(sorted(set(JOURNAL_HORIZONS) | {days})) if f"score_{days}d" in table else JOURNAL_HORIZONS
    facts = build_facts(now, table, horizons=horizons)
    result = JournalFacts(facts=facts, days=days)
    result.lights = lights_for(facts.matched, table, days)
    matched = facts.matched
    directed = matched[matched["type"].isin(KINDS)] if not matched.empty else matched
    result.main = main_kind(now, directed["type"].value_counts().to_dict() if not directed.empty else {})
    if not matched.empty:
        neither = matched[matched["type"] == NO_DIRECTION]
        result.neither = int(len(neither))
        column = f"move_{days}d"
        if result.neither and column in neither:
            result.neither_move = _horizon_facts(neither[column])
    return result


def journal_lines(journal: JournalFacts, language: str = DEFAULT_LANGUAGE) -> list[str]:
    """The diary's block of the fact sheet, worded in ``language``; fewer than three similar entries give dates only."""
    t = translator(language)
    facts = journal.facts
    if facts.matched.empty:
        lines = [t("journal.none")]
    else:
        fields = _pairs(facts, facts.matched_on, language)
        if len(facts.matched) < facts.min_group:
            lines = [t("journal.few", n=len(facts.matched), fields=fields, dates=t("punct.list").join(facts.dates()), min_group=facts.min_group)]
        else:
            lines = [t("journal.many", n=len(facts.matched), fields=fields)]
            for kind in KINDS:
                type_facts = facts.by_type.get(kind)
                if type_facts is None:
                    continue
                lines.append(t(f"journal.of_those.{kind}", n=type_facts.n))
                if type_facts.too_recent:
                    lines.append(t("journal.too_recent", n=type_facts.too_recent))
                for days, h in type_facts.horizons.items():
                    lines.append(t("journal.horizon", days=days, due=h.due, right=h.right, mean=_pct(h.mean), worst=_pct(h.worst), best=_pct(h.best)))
            if journal.neither:
                move = journal.neither_move
                if move is None:
                    lines.append(t("journal.neither_not_yet", n=journal.neither, days=journal.days))
                else:
                    lines.append(t("journal.neither", n=journal.neither, days=journal.days, mean=_pct(move.mean), due=move.due))
    for kind in journal.shown():
        lines += light_lines(journal.lights[kind], t(f"journal.kind.{kind}"), "journal", language)
    return lines
