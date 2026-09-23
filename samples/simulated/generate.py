"""Step 3 of the simulated ledger: write the two books.

One set of trades and journal entries is made once — times, coins, prices,
quantities — and written twice:

- ``habits/``: the five habits are arranged. 70% of the chasing (H1),
  panic-selling (H2) and blogger-following (H3) sentences land on the third of
  their kind whose 30-day score turned out worst; 70% of the calm dip-buying
  sentences (H5) on the best third; everything else lands at random. Regular
  buying (H4) is random too, but drawn evenly from not-yet-due / worst / middle
  / best in proportion to their sizes, so that it neither favours nor avoids
  good outcomes even by chance. A mirror reading this book should see H1–H3
  below usual, H5 above usual, H4 like usual.
- ``control/``: exactly the same trades, entries, times, prices and
  quantities; the same sentences, used the same number of times, but all
  placed at random. Nothing should stand out.

In both books a sentence goes only to its own kind (buy / sell / journal
direction), and its words about the market agree with the prior 7-day change
of that moment. Prices are drawn between the high and the low of that hour's
real Binance candle. Times are random: about 30% within 48 hours after a 7-day
move of more than 10%, the rest following the month / weekday / hour shares
of ``habit_summary.json`` (or flat defaults without it).

Without ``--fields`` the sentences' ``intended`` fields stand in for the
extracted ones (smoke runs with ``tiny_bank.json``). Smoke run, under a minute:

    python samples/simulated/generate.py --bank samples/simulated/tiny_bank.json \\
        --data-dir data --out /tmp/sim-smoke --trades 60 --buys 40 --diaries 30
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import simlib as S  # noqa: E402
from ledger_mirror.guard import repo_root  # noqa: E402
from ledger_mirror.prices import HOUR_MS, CandleFetchError, CandleStore, to_ms  # noqa: E402
from ledger_mirror.strict_check import strict_check, strict_check_report  # noqa: E402

START = datetime(2024, 12, 25, tzinfo=timezone.utc)
END = datetime(2026, 9, 23, tzinfo=timezone.utc)
FIRST_TRADE = START + timedelta(minutes=5)  # after the opening deposit
FEE_RATE = Decimal("0.001")
MIN_VALUE = Decimal("5")
EVENT_SHARE = 0.30
EVENT_MOVE = 0.10
EVENT_HOURS = 48
WORDED_SHARE = 0.90
MAX_ASSETS = 8
TARGET_SHARE = 0.70
TARGET = {"H1": "worst", "H2": "worst", "H3": "worst", "H5": "best"}
BUY_STYLE = {"H1": "impulsive", "H3": "impulsive", "H4": "dca"}
SELL_STYLE = {"H2": "panic"}

# Full-size uses per habit (51B §2 reference amounts); scaled for smaller runs.
FULL = {"trades": 1314, "diaries": 1665}
TRADE_PLAN = {"buy": {"H1": 150, "H3": 120, "H4": 150, "H5": 100}, "sell": {"H2": 110}}
DIARY_DIRECTIONS = {"buy": 750, "sell": 415, "none": 500}
# Habits that aim at the same third must fit into it: 70% × (H1 + H3) and 70% × H2 stay
# below a third of their direction's due entries, or the later habit is left without room.
DIARY_PLAN = {"buy": {"H1": 170, "H3": 130, "H5": 150}, "sell": {"H2": 160}, "none": {}}
NONE_DIARY_WITH_COIN = 0.20

DEFAULT_SUMMARY = {"asset_share": {"BTC": 0.4, "ETH": 0.25, "SOL": 0.2, "DOGE": 0.15}}
ASSET_NAMES = {
    "BTC": "Bitcoin", "ETH": "Ethereum", "ADA": "Cardano", "SOL": "Solana", "NIGHT": "Midnight", "DOGE": "Dogecoin",
    "WCT": "WalletConnect Token", "POL": "Polygon Ecosystem Token", "BNB": "BNB", "XRP": "XRP", "SUI": "Sui",
    "PENGU": "Pudgy Penguins", "APT": "Aptos", "SEI": "Sei",
}
BLOGGER_WEIGHTS = (5, 4, 4, 3, 3, 3, 2, 2, 2, 2, 1, 1, 1, 1)


# ---------------------------------------------------------------- entries

@dataclass
class Entry:
    id: str
    kind: str  # "trade" or "diary"
    side: str  # trade: buy / sell; diary: buy / sell / none (its direction)
    asset: str | None  # a diary without a coin has None; its market is BTC's
    moment: datetime
    event: bool
    u: float = 0.0  # fixed draw for the amount
    price: Decimal | None = None
    base: float | None = None
    moves: dict = field(default_factory=dict)
    score: float | None = None
    tercile: str | None = None
    silent: bool = False
    habit: dict = field(default_factory=dict)  # book → habit
    template: dict = field(default_factory=dict)  # book → sentence id
    blogger: dict = field(default_factory=dict)  # book → blogger
    quantity: Decimal | None = None
    total: Decimal | None = None
    fee: Decimal | None = None

    @property
    def pool(self) -> tuple[str, str]:
        return (self.kind, self.side)

    @property
    def market_asset(self) -> str:
        return self.asset or "BTC"


def dec_str(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def places_for(value: Decimal) -> int:
    if value >= 1000:
        return 2
    if value >= 1:
        return 4
    if value >= Decimal("0.01"):
        return 6
    return 8


def draw_price(series: S.Series, hour_ms: int, rng: random.Random) -> Decimal:
    i = series.row(hour_ms)
    low, high = Decimal(repr(float(series.low[i]))), Decimal(repr(float(series.high[i])))
    if high <= low:
        return low
    raw = low + (high - low) * Decimal(repr(rng.random()))
    for places in (places_for(raw), places_for(raw) + 2, places_for(raw) + 4):
        step = Decimal(1).scaleb(-places)
        price = raw.quantize(step, ROUND_HALF_UP)
        if price < low:
            price = raw.quantize(step, ROUND_CEILING)
        if price > high:
            price = raw.quantize(step, ROUND_FLOOR)
        if low <= price <= high and price > 0:
            return price
    return low


# ---------------------------------------------------------------- time

class TimeSampler:
    def __init__(self, summary: dict, series: dict[str, S.Series], rng: random.Random) -> None:
        self.rng = rng
        self.series = series
        months, cursor = [], START.replace(day=1)
        while cursor < END:
            months.append(cursor.strftime("%Y-%m"))
            cursor = (cursor + timedelta(days=32)).replace(day=1)
        shares = summary.get("month_share") or {}
        self.months = months
        self.month_weights = [shares.get(m, 0.0) for m in months] if shares else [1.0] * len(months)
        if sum(self.month_weights) <= 0:
            self.month_weights = [1.0] * len(months)
        weekday = summary.get("weekday_share") or {}
        self.weekday_weights = [float(weekday.get(str(d), 0.0)) for d in range(7)] if weekday else [1.0] * 7
        hour = summary.get("hour_share") or {}
        self.hour_weights = [float(hour.get(str(h), 0.0)) for h in range(24)] if hour else [1.0] * 24
        self.triggers = {asset: self._triggers(s) for asset, s in series.items()}

    @staticmethod
    def _triggers(series: S.Series) -> np.ndarray:
        """Hours whose prior 7-day change is beyond ±10%, inside the window."""
        closes = pd.Series(series.close, index=series.opens)
        prev1 = closes.reindex(series.opens - HOUR_MS).to_numpy()
        prev169 = closes.reindex(series.opens - 169 * HOUR_MS).to_numpy()
        with np.errstate(invalid="ignore", divide="ignore"):
            change = prev1 / prev169 - 1.0
        inside = (series.opens >= to_ms(START)) & (series.opens < to_ms(END))
        return series.opens[inside & (np.abs(change) > EVENT_MOVE)]

    def eligible(self, asset: str, moment: datetime) -> bool:
        if not (FIRST_TRADE <= moment < END):
            return False
        series = self.series[asset]
        ms = to_ms(moment)
        hour = ms - ms % HOUR_MS
        return series.row(hour) is not None and series.change(ms, 168) is not None and series.change(ms, 24) is not None

    def normal(self, asset: str) -> datetime:
        for _ in range(100000):
            month = self.rng.choices(self.months, weights=self.month_weights)[0]
            first = datetime.strptime(month + "-01", "%Y-%m-%d").replace(tzinfo=timezone.utc)
            days = [first + timedelta(days=d) for d in range(31) if (first + timedelta(days=d)).month == first.month]
            days = [d for d in days if START <= d < END]
            if not days:
                continue
            day = self.rng.choices(days, weights=[self.weekday_weights[d.weekday()] for d in days])[0]
            hour = self.rng.choices(range(24), weights=self.hour_weights)[0]
            moment = day + timedelta(hours=hour, minutes=self.rng.randrange(60), seconds=self.rng.randrange(60))
            if self.eligible(asset, moment):
                return moment
        raise RuntimeError(f"no eligible time for {asset}")

    def event(self, asset: str) -> datetime | None:
        triggers = self.triggers[asset]
        if len(triggers) == 0:
            return None
        for _ in range(1000):
            start = datetime.fromtimestamp(int(self.rng.choice(triggers)) / 1000, tz=timezone.utc)
            moment = start + timedelta(seconds=self.rng.randrange(EVENT_HOURS * 3600))
            if self.eligible(asset, moment):
                return moment
        return None

    def draw(self, asset: str, event: bool) -> tuple[datetime, bool]:
        if event:
            moment = self.event(asset)
            if moment is not None:
                return moment, True
        return self.normal(asset), False


# ---------------------------------------------------------------- market facts of an entry

def price_entry(entry: Entry, series: dict[str, S.Series], now: datetime, rng: random.Random) -> None:
    s = series[entry.market_asset]
    ms = to_ms(entry.moment)
    hour = ms - ms % HOUR_MS
    entry.moves = {"7d": s.change(ms, 168), "24h": s.change(ms, 24)}
    if entry.kind == "trade":
        entry.price = draw_price(s, hour, rng)
        sign = 1.0 if entry.side == "buy" else -1.0
        entry.score = S.outcome(s, entry.moment, float(entry.price), sign, now)
    else:
        entry.base = s.close_of(hour)
        sign = -1.0 if entry.side == "sell" else 1.0  # a diary without direction records the plain move
        entry.score = S.outcome(s, entry.moment, entry.base, sign, now)


def terciles(entries: list[Entry]) -> dict[str, tuple[float, float]]:
    """Set ``tercile`` on every due entry, per pool; return each pool's (worst max, best min)."""
    bands = {}
    by_pool = defaultdict(list)
    for e in entries:
        e.tercile = None
        if e.score is not None and e.side != "none":
            by_pool[e.pool].append(e)
    for pool, members in by_pool.items():
        members.sort(key=lambda e: e.score)
        third = round(len(members) / 3)
        for i, e in enumerate(members):
            e.tercile = "worst" if i < third else ("best" if i >= len(members) - third else "mid")
        worst_max = members[third - 1].score if third else float("-inf")
        best_min = members[len(members) - third].score if third else float("inf")
        bands[pool] = (worst_max, best_min)
    return bands


def band_of(score: float | None, band: tuple[float, float] | None) -> str | None:
    if score is None or band is None:
        return None
    worst_max, best_min = band
    if score <= worst_max:
        return "worst"
    if score >= best_min:
        return "best"
    return "mid"


# ---------------------------------------------------------------- sentences to entries

class Assigner:
    def __init__(self, bank: dict, rng: random.Random) -> None:
        self.rng = rng
        self.bank = bank
        self.by_pool: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for s in bank["sentences"]:
            if s["kind"] == "diary":
                self.by_pool[("diary", s["direction"] or "none")].append(s)
            else:
                self.by_pool[("trade", s["kind"])].append(s)

    def templates(self, pool, habit) -> list[dict]:
        return [s for s in self.by_pool[pool] if s["habit"] == habit]

    def fits(self, entry: Entry, habit: str) -> bool:
        return any(S.compatible(s, entry.moves, entry.asset is not None) for s in self.templates(entry.pool, habit))

    def habits_in(self, pool) -> list[str]:
        return sorted({s["habit"] for s in self.by_pool[pool]})

    def arranged(self, entries: list[Entry], plan: dict[str, int], book: str) -> None:
        """The habits book: H4 at random; not-due at random; targeted habits 70% into their third."""
        rng = self.rng
        free = list(entries)
        rng.shuffle(free)
        remaining = {h: n for h, n in plan.items() if n > 0}

        def take(candidates: list[Entry], habit: str, n: int) -> int:
            picked = 0
            for e in candidates:
                if picked >= n:
                    break
                if book not in e.habit and self.fits(e, habit):
                    e.habit[book] = habit
                    picked += 1
            return picked

        # H4 (and any other untargeted habit): random, but spread over not-due / worst / middle / best
        # in proportion to their sizes, so that chance alone does not push the group off the usual.
        strata = {name: [e for e in free if (e.tercile or "not_due") == name] for name in ("not_due", "worst", "mid", "best")}
        for habit in [h for h in remaining if h not in TARGET]:
            fitting = {name: [e for e in members if book not in e.habit and self.fits(e, habit)] for name, members in strata.items()}
            total = sum(len(v) for v in fitting.values())
            exact = {name: remaining[habit] * len(v) / total if total else 0 for name, v in fitting.items()}
            quota = {name: int(x) for name, x in exact.items()}
            for name in sorted(exact, key=lambda k: exact[k] - quota[k], reverse=True)[: remaining[habit] - sum(quota.values())]:
                quota[name] += 1
            for name, members in fitting.items():
                remaining[habit] -= take(members, habit, quota[name])
        # Entries whose 30 days have not passed take no part in the arrangement: any habit, in proportion.
        other_left = max(0, len(entries) - sum(plan.values()))
        for e in [e for e in free if e.score is None and book not in e.habit]:
            options = [h for h, n in remaining.items() if n > 0 and self.fits(e, h)]
            weights = [remaining[h] for h in options] + [other_left]
            if sum(weights) <= 0:
                continue
            habit = rng.choices(options + ["other"], weights=weights)[0]
            if habit == "other":
                other_left -= 1
                continue
            e.habit[book] = habit
            remaining[habit] -= 1
        targeted = [h for h in remaining if h in TARGET and remaining[h] > 0]

        def scarcity(habit: str) -> float:
            third = [e for e in free if e.tercile == TARGET[habit] and book not in e.habit and self.fits(e, habit)]
            return len(third) / max(1, remaining[habit])

        for habit in sorted(targeted, key=scarcity):
            n = remaining[habit]
            n_target = round(TARGET_SHARE * n)
            inside = [e for e in free if e.tercile == TARGET[habit]]
            outside = [e for e in free if e.tercile is not None and e.tercile != TARGET[habit]]
            got = take(inside, habit, n_target)
            got += take(outside, habit, n - got)
            remaining[habit] -= got
        for e in entries:
            e.habit.setdefault(book, "other")

    def at_random(self, entries: list[Entry], counts: dict[str, int], book: str) -> None:
        """The control book: the same number of uses per habit, placed at random."""
        rng = self.rng
        order = list(entries)
        rng.shuffle(order)
        habits = [h for h in counts if h != "other" and counts[h] > 0]
        fit_counts = {h: sum(self.fits(e, h) for e in order) for h in habits}
        for habit in sorted(habits, key=lambda h: fit_counts[h] / counts[h]):
            left = counts[habit]
            for e in order:
                if left == 0:
                    break
                if book not in e.habit and self.fits(e, habit):
                    e.habit[book] = habit
                    left -= 1
        for e in entries:
            e.habit.setdefault(book, "other")

    def choose_templates(self, entries: list[Entry], book: str) -> None:
        usage: Counter = Counter()
        order = list(entries)
        self.rng.shuffle(order)
        for e in order:
            options = [s for s in self.templates(e.pool, e.habit[book]) if S.compatible(s, e.moves, e.asset is not None)]
            if not options:
                raise RuntimeError(f"{e.id}: no {e.habit[book]} sentence fits (book {book})")
            low = min(usage[s["id"]] for s in options)
            chosen = self.rng.choice([s for s in options if usage[s["id"]] == low])
            usage[chosen["id"]] += 1
            e.template[book] = chosen["id"]
            bloggers = self.bank["bloggers"]
            weights = [BLOGGER_WEIGHTS[i] if i < len(BLOGGER_WEIGHTS) else 1 for i in range(len(bloggers))]
            e.blogger[book] = self.rng.choices(bloggers, weights=weights)[0]


# ---------------------------------------------------------------- money

def simulate(trades: list[Entry], cash0: Decimal) -> Entry | None:
    """Fill quantities in time order; return the first trade that cannot be done."""
    cash = cash0
    holdings: dict[str, Decimal] = defaultdict(Decimal)
    step = Decimal("0.00000001")
    for t in sorted(trades, key=lambda e: e.moment):
        style_buy = BUY_STYLE.get(t.habit.get("habits", "other"), "normal")
        style_sell = SELL_STYLE.get(t.habit.get("habits", "other"), "normal")
        u = Decimal(repr(t.u))
        if t.side == "buy":
            if style_buy == "dca":
                spend = Decimal(30) + Decimal(50) * u
            else:
                low, high = (Decimal("0.05"), Decimal("0.20")) if style_buy == "impulsive" else (Decimal("0.02"), Decimal("0.08"))
                spend = cash * (low + (high - low) * u)
            spend = min(spend, cash / Decimal("1.0011"))
            quantity = (spend / t.price).quantize(step, ROUND_DOWN)
            total = (quantity * t.price).quantize(step, ROUND_HALF_UP)
            fee = (total * FEE_RATE).quantize(step, ROUND_HALF_UP)
            if quantity <= 0 or total < MIN_VALUE or total + fee > cash:
                return t
            cash -= total + fee
            holdings[t.asset] += quantity
        else:
            low, high = (Decimal("0.40"), Decimal("1.00")) if style_sell == "panic" else (Decimal("0.10"), Decimal("0.60"))
            share = low + (high - low) * u
            held = holdings[t.asset]
            quantity = held if share >= 1 else (held * share).quantize(step, ROUND_DOWN)
            quantity = min(quantity, held)
            total = (quantity * t.price).quantize(step, ROUND_HALF_UP)
            fee = (total * FEE_RATE).quantize(step, ROUND_HALF_UP)
            if quantity <= 0 or total < MIN_VALUE:
                return t
            holdings[t.asset] -= quantity
            cash += total - fee
        t.quantity, t.total, t.fee = quantity, total, fee
    return None


# ---------------------------------------------------------------- writing

def fields_for(sentence: dict, record: dict | None, values: dict[str, str], note: str) -> dict:
    if record is None:  # smoke run: intended fields, no evidence
        fields = {name: "unstated" for name in ("valence", "arousal", "expectation", "intent", "reason", "horizon", "certainty", "self_control")}
        fields.update(sentence["intended"])
        fields.update({"assets_mentioned": [values["coin"]] if "coin" in values else [], "summary_en": "", "evidence": []})
        return {"fields": fields, "rounds": 0, "accepted": False, "problems": [], "repaired": [], "dropped": []}
    swapped = S.substitute_fields(sentence, record, values)
    problems = S.evidence_problems(note, swapped["fields"])
    if problems:
        raise RuntimeError(f"evidence not found after filling {sentence['id']} into {note!r}: {problems}")
    return swapped


def slot_values(entry: Entry, sentence: dict, book: str) -> dict[str, str]:
    values = {}
    if "coin" in sentence["slots"]:
        values["coin"] = entry.asset
    if "blogger" in sentence["slots"]:
        values["blogger"] = entry.blogger[book]
    if "pct" in sentence["slots"]:
        values["pct"] = S.pct_value(sentence, entry.moves)
    return values


def write_book(book: str, out: Path, trades: list[Entry], diaries: list[Entry], assets: list[str], bank: dict,
               bank_fields: dict, cash0: Decimal, now: datetime) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    sentences = {s["id"]: s for s in bank["sentences"]}
    fingerprints = bank.get("fingerprints", {})
    trade_rows, notes_lines, key_trades = [], [], []
    for t in trades:
        occurred = S.iso_utc(t.moment)
        created = t.moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        row = {
            "id": t.id, "occurredAt": occurred, "occurredTimeZone": "UTC", "timePrecision": "second", "type": t.side,
            "assetSymbol": t.asset, "quantity": dec_str(t.quantity), "price": dec_str(t.price), "totalValue": dec_str(t.total),
            "currency": "USDT", "fee": dec_str(t.fee), "feeCurrency": "USDT", "platform": "Simulated Exchange",
        }
        key = {"id": t.id, "at": occurred, "type": t.side, "asset": t.asset, "silent": t.silent, "event_time": t.event,
               "move_7d": t.moves["7d"], "move_24h": t.moves["24h"], "score_30d": t.score, "tercile": t.tercile}
        if not t.silent:
            sentence = sentences[t.template[book]]
            values = slot_values(t, sentence, book)
            note = S.fill_text(sentence, values)
            row["note"] = note
            record = fields_for(sentence, bank_fields.get(sentence["id"]), values, note)
            notes_lines.append({"trade_id": t.id, "note": note, "source": "at_the_time", "fields": record["fields"],
                                "rounds": record["rounds"], "accepted": record["accepted"], "problems": record["problems"],
                                "repaired": record["repaired"], "dropped": record["dropped"]})
            habit = t.habit[book]
            key.update({"habit": habit, "template": sentence["id"], "fingerprint": fingerprints.get(habit, sentence["intended"]),
                        "direction": t.side, "targeted": (t.tercile == TARGET[habit]) if habit in TARGET and t.tercile else None,
                        "slots": values})
        else:
            key.update({"habit": None, "template": None})
        row["createdAt"] = created
        row["updatedAt"] = created
        trade_rows.append(row)
        key_trades.append(key)

    journal_lines, journal_fields, key_journal = [], [], []
    for d in diaries:
        sentence = sentences[d.template[book]]
        values = slot_values(d, sentence, book)
        text = S.fill_text(sentence, values)
        at = S.iso_utc(d.moment)
        journal_lines.append({"id": d.id, "at": at, "asset": d.asset, "text": text})
        record = fields_for(sentence, bank_fields.get(sentence["id"]), values, text)
        journal_fields.append({"entry_id": d.id, "note": text, "source": "journal", "fields": record["fields"],
                               "rounds": record["rounds"], "accepted": record["accepted"], "problems": record["problems"],
                               "repaired": record["repaired"], "dropped": record["dropped"]})
        habit = d.habit[book]
        key_journal.append({
            "id": d.id, "at": at, "asset": d.asset, "market_asset": d.market_asset, "habit": habit, "template": sentence["id"],
            "fingerprint": fingerprints.get(habit, sentence["intended"]), "direction": None if d.side == "none" else d.side,
            "event_time": d.event, "move_7d": d.moves["7d"], "move_24h": d.moves["24h"], "score_30d": d.score,
            "score_note": "30-day move from the close of this hour; negated for direction sell; plain move when no direction",
            "tercile": d.tercile, "targeted": (d.tercile == TARGET[habit]) if habit in TARGET and d.tercile else None, "slots": values,
        })

    stamp = START.strftime("%Y-%m-%dT%H:%M:%SZ")
    backup = {
        "backupFormatVersion": 3,
        "appVersion": "0.1.0-simulated",
        "exportedAt": now.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "ledgerSchemaVersion": 5,
        "ledgerData": {
            "schemaVersion": 5,
            "assets": [
                {"id": f"asset-sim-{a.lower()}", "symbol": a, "name": ASSET_NAMES.get(a, a), "quoteCurrency": "USDT",
                 "binanceMapping": {"provider": "binance", "symbol": f"{a}USDT", "baseAsset": a, "quoteAsset": "USDT"},
                 "createdAt": stamp, "updatedAt": stamp}
                for a in assets
            ],
            "trades": trade_rows,
            "cashEvents": [{
                "id": "cash-sim-001", "occurredAt": S.iso_utc(START), "occurredTimeZone": "UTC", "timePrecision": "second",
                "type": "deposit", "currency": "USDT", "amount": dec_str(cash0), "note": "Simulated opening deposit.",
                "createdAt": stamp, "updatedAt": stamp,
            }],
            "assetTransfers": [],
            "priceSnapshots": [],
            "feeRules": [],
        },
    }
    (out / "simulated-ledger-backup-v3.json").write_text(json.dumps(backup, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_jsonl(out / "notes_fields.jsonl", notes_lines)
    write_jsonl(out / "journal.jsonl", journal_lines)
    write_jsonl(out / "journal_fields.jsonl", journal_fields)
    answer = {
        "about": f"answer key of the {book} book; the mirror never reads this file",
        "book": book,
        "fingerprints": fingerprints,
        "target_share": TARGET_SHARE if book == "habits" else None,
        "score": "score_30d as outcomes.py: close of the hour containing moment + 30 days vs the trade price, sign-flipped for a sell; None = not due",
        "moves": "move_7d / move_24h: close(h-1h) / close(h-169h or h-25h) - 1 with h the hour of the moment (checkup.return_before convention)",
        "trades": key_trades,
        "journal": key_journal,
    }
    (out / "answer_key.json").write_text(json.dumps(answer, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    problems = strict_check(backup)
    return {"strict_check": strict_check_report(problems), "problems": len(problems), "notes": len(notes_lines), "journal": len(journal_lines)}


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


# ---------------------------------------------------------------- main

def scaled(plan: dict, factor: float) -> dict:
    return {k: round(v * factor) for k, v in plan.items()}


def choose_assets(summary: dict, store: CandleStore, now: datetime) -> dict[str, S.Series]:
    series = {}
    shares = summary.get("asset_share") or DEFAULT_SUMMARY["asset_share"]
    for asset in sorted(shares, key=lambda a: -shares[a]):
        if len(series) == MAX_ASSETS:
            break
        try:
            series[asset] = S.load_series(store, asset, START - timedelta(days=9), now)
        except (CandleFetchError, ValueError) as error:
            print(f"skip {asset}: {error}")
    if "BTC" not in series:
        series["BTC"] = S.load_series(store, "BTC", START - timedelta(days=9), now)
    return series


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--summary", default=None, help="habit_summary.json (flat defaults without it)")
    parser.add_argument("--bank", required=True, help="bank.json or tiny_bank.json")
    parser.add_argument("--fields", default=None, help="bank_fields.jsonl from extract_bank.py")
    parser.add_argument("--data-dir", required=True, help="the candle cache directory (as ledger-mirror --data-dir)")
    parser.add_argument("--out", required=True, help="directory that receives habits/ and control/")
    parser.add_argument("--trades", type=int, default=FULL["trades"])
    parser.add_argument("--buys", type=int, default=876)
    parser.add_argument("--diaries", type=int, default=FULL["diaries"])
    parser.add_argument("--cash", default="10000")
    parser.add_argument("--seed", type=int, default=20260923)
    args = parser.parse_args(argv)

    out = Path(args.out).expanduser().resolve()
    root = repo_root()
    private_inputs = [p for p in (args.summary, args.fields) if p]
    if root is not None and (out == root or root in out.parents) and private_inputs:
        print(f"refusing to write {out}: inside the repository while reading private inputs", file=sys.stderr)
        return 2

    rng = random.Random(args.seed)
    now = datetime.now(timezone.utc)
    summary = json.loads(Path(args.summary).expanduser().read_text(encoding="utf-8")) if args.summary else DEFAULT_SUMMARY
    bank = S.load_bank(args.bank)
    bank_fields = S.load_bank_fields(args.fields)
    store = CandleStore(Path(args.data_dir).expanduser())
    series = choose_assets(summary, store, now)
    shares = summary.get("asset_share") or DEFAULT_SUMMARY["asset_share"]
    assets = [a for a in sorted(series, key=lambda a: -shares.get(a, 0)) if a in shares]
    weights = [shares[a] for a in assets]
    sampler = TimeSampler(summary, series, rng)
    cash0 = Decimal(args.cash)

    # trades: coin, time, price, score
    sides = ["buy"] * args.buys + ["sell"] * (args.trades - args.buys)
    rng.shuffle(sides)
    trades = []
    for side in sides:
        asset = rng.choices(assets, weights=weights)[0]
        moment, event = sampler.draw(asset, rng.random() < EVENT_SHARE)
        trades.append(Entry(id="", kind="trade", side=side, asset=asset, moment=moment, event=event, u=rng.random()))
    for t in trades:
        price_entry(t, series, now, rng)
    silent = set(rng.sample(range(len(trades)), round(len(trades) * (1 - WORDED_SHARE))))
    for i, t in enumerate(trades):
        t.silent = i in silent

    # journal entries: direction fixed first, then coin, time, score
    factor = args.diaries / FULL["diaries"]
    directions = scaled(DIARY_DIRECTIONS, factor)
    directions["none"] = args.diaries - directions["buy"] - directions["sell"]
    sides = [d for d, n in directions.items() for _ in range(n)]
    rng.shuffle(sides)
    diaries = []
    for side in sides:
        with_coin = side != "none" or rng.random() < NONE_DIARY_WITH_COIN
        asset = rng.choices(assets, weights=weights)[0] if with_coin else None
        moment, event = sampler.draw(asset or "BTC", rng.random() < EVENT_SHARE)
        diaries.append(Entry(id="", kind="diary", side=side, asset=asset, moment=moment, event=event))
    for d in diaries:
        price_entry(d, series, now, rng)

    everything = trades + diaries
    terciles(everything)
    assigner = Assigner(bank, rng)
    trade_factor = args.trades / FULL["trades"]
    plans = {("trade", k): scaled(v, trade_factor) for k, v in TRADE_PLAN.items()}
    plans.update({("diary", k): scaled(v, factor) for k, v in DIARY_PLAN.items()})
    pools = defaultdict(list)
    for e in everything:
        if not e.silent:
            pools[e.pool].append(e)
    for pool, members in pools.items():
        present = assigner.habits_in(pool)
        plan = {h: n for h, n in plans.get(pool, {}).items() if h in present}
        assigner.arranged(members, plan, "habits")
    for pool, members in pools.items():
        counts = Counter(e.habit["habits"] for e in members)
        assigner.at_random(members, dict(counts), "control")
    for book in ("habits", "control"):
        for members in pools.values():
            assigner.choose_templates(members, book)

    # money: redraw the time of any trade that cannot be done, keeping its third, due state and sentences
    moved = 0
    for _ in range(20000):
        bad = simulate(trades, cash0)
        if bad is None:
            break
        bands = {pool: band for pool, band in _bands(everything).items()}
        relocate(bad, sampler, series, now, rng, assigner, bank, bands)
        moved += 1
    else:
        raise RuntimeError("could not make every trade affordable")
    before = {id(e): e.tercile for e in everything}
    terciles(everything)
    changed = sum(before[id(e)] != e.tercile for e in everything)
    if changed:
        raise RuntimeError(f"{changed} entries changed third after moving trades")

    trades.sort(key=lambda e: e.moment)
    for i, t in enumerate(trades, start=1):
        t.id = f"sim-trade-{i:04d}"
    diaries.sort(key=lambda e: e.moment)
    for i, d in enumerate(diaries, start=1):
        d.id = f"j-{i:04d}"

    for book in ("habits", "control"):
        for pool, members in sorted(pools.items()):
            uses = Counter(e.habit[book] for e in members)
            parts = []
            for habit in sorted(uses):
                due = [e for e in members if e.habit[book] == habit and e.tercile]
                if habit in TARGET:
                    inside = sum(e.tercile == TARGET[habit] for e in due)
                    share = inside / len(due) if due else 0.0
                    parts.append(f"{habit} {uses[habit]} (due {len(due)}, in the {TARGET[habit]} third {inside} = {share:.0%})")
                    if book == "habits" and due and share < TARGET_SHARE - 0.05:
                        print(f"WARNING: {pool} {habit} reached only {share:.0%} of its third", file=sys.stderr)
                else:
                    parts.append(f"{habit} {uses[habit]}")
            print(f"{book} {pool[0]}/{pool[1]}: " + ", ".join(parts))

    report = {"assets": assets, "moved_for_money": moved, "now": now.isoformat(), "seed": args.seed}
    for book in ("habits", "control"):
        report[book] = write_book(book, out / book, trades, diaries, assets, bank, bank_fields, cash0, now)
    print(json.dumps({k: v for k, v in report.items() if k not in ("habits", "control")}, ensure_ascii=False))
    for book in ("habits", "control"):
        r = report[book]
        print(f"{book}: {len(trades)} trades ({sum(t.side == 'buy' for t in trades)} buy), {r['notes']} with words, "
              f"{r['journal']} journal entries; strict-check: {r['strict_check']}")
    return 0 if all(report[b]["problems"] == 0 for b in ("habits", "control")) else 1


def _bands(entries: list[Entry]) -> dict:
    by_pool = defaultdict(list)
    for e in entries:
        if e.score is not None and e.side != "none":
            by_pool[e.pool].append(e.score)
    bands = {}
    for pool, scores in by_pool.items():
        scores.sort()
        third = round(len(scores) / 3)
        bands[pool] = (scores[third - 1] if third else float("-inf"), scores[len(scores) - third] if third else float("inf"))
    return bands


def relocate(t: Entry, sampler: TimeSampler, series: dict, now: datetime, rng: random.Random,
             assigner: Assigner, bank: dict, bands: dict) -> None:
    sentences = {s["id"]: s for s in bank["sentences"]}
    templates = [sentences[i] for i in t.template.values()] if not t.silent else []
    for _ in range(5000):
        moment, event = sampler.draw(t.asset, rng.random() < EVENT_SHARE)
        trial = Entry(id=t.id, kind=t.kind, side=t.side, asset=t.asset, moment=moment, event=event)
        price_entry(trial, series, now, rng)
        if (trial.score is None) != (t.score is None):
            continue
        if t.score is not None and band_of(trial.score, bands.get(t.pool)) != t.tercile:
            continue
        if not all(S.compatible(s, trial.moves, True) for s in templates):
            continue
        t.moment, t.event, t.price, t.moves, t.score = trial.moment, trial.event, trial.price, trial.moves, trial.score
        return
    raise RuntimeError(f"no other time found for a {t.side} of {t.asset}")


if __name__ == "__main__":
    sys.exit(main())
