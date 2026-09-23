"""Shared pieces of the simulated-ledger scripts: candles, market moves, sentences.

Market moves follow the convention of ``checkup.return_before``: for a moment
in hour ``h`` the prior 24-hour change is ``close(h − 1 h) ÷ close(h − 25 h) − 1``
and the prior 7-day change is ``close(h − 1 h) ÷ close(h − 169 h) − 1`` —
only candles that had closed before the moment.

Outcomes follow ``outcomes.py``: the 30-day score of a trade is the close of
the hourly candle containing ``moment + 30 days`` against the execution price,
sign-flipped for a sell. A journal entry starts from the close of its own hour.
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from ledger_mirror.agents.checker import quote_in_note
from ledger_mirror.prices import HOUR_MS, CandleStore, to_ms

FIELDS5 = ("valence", "arousal", "intent", "reason", "expectation")
HORIZON_DAYS = 30


# ---------------------------------------------------------------- sentences

def load_bank(path: str | Path) -> dict:
    raw = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    if isinstance(raw, list):
        raw = {"sentences": raw}
    raw.setdefault("defaults", {"coin": "SOL", "blogger": "测试博主甲", "pct": "23%"})
    raw.setdefault("bloggers", [raw["defaults"]["blogger"]])
    for sentence in raw["sentences"]:
        if sentence["kind"] == "diary" and "direction" not in sentence:
            sentence["direction"] = direction_of(sentence["intended"])
        sentence.setdefault("min_move", 0)
        sentence.setdefault("slots", {})
    return raw


def load_bank_fields(path: str | Path | None) -> dict[str, dict]:
    if path is None:
        return {}
    records = {}
    for line in Path(path).expanduser().read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            records[record["id"]] = record
    return records


def direction_of(fields: dict) -> str | None:
    """51B 2.2 / 50A D-3c: buy or add → buy; sell or reduce → sell; otherwise by expectation."""
    intent, expectation = fields.get("intent", "unstated"), fields.get("expectation", "unstated")
    if intent in ("buy", "add"):
        return "buy"
    if intent in ("sell", "reduce"):
        return "sell"
    if intent in ("hold", "wait", "unstated"):
        if expectation == "up":
            return "buy"
        if expectation == "down":
            return "sell"
    return None


def five(fields: dict) -> tuple[str, ...]:
    return tuple(fields.get(name, "unstated") for name in FIELDS5)


def fill_text(sentence: dict, values: dict[str, str]) -> str:
    """The sentence with each slot's default replaced by ``values[slot]``."""
    text = sentence["text"]
    for name, spec in sentence["slots"].items():
        if name in values:
            text = text.replace(spec["default"], values[name], 1)
    return text


def _replace_coin(text: str, default: str, coin: str, english: bool) -> str:
    if english:
        text = re.sub(rf"\b{re.escape(default)}\b", coin, text, flags=re.IGNORECASE)
        return re.sub(r"\bSolana\b", coin, text, flags=re.IGNORECASE) if default == "SOL" else text
    return re.sub(re.escape(default), coin, text, flags=re.IGNORECASE)


def substitute_fields(sentence: dict, record: dict, values: dict[str, str]) -> dict:
    """The extraction record of the default sentence, rewritten for the filled one:
    evidence quotes, assets_mentioned, summary_en and the checker's problem lines."""
    record = copy.deepcopy(record)
    slots = sentence["slots"]

    def swap(text: str, english: bool = False) -> str:
        for name, spec in slots.items():
            if name not in values:
                continue
            if name == "coin":
                text = _replace_coin(text, spec["default"], values[name], english)
            else:
                text = text.replace(spec["default"], values[name])
        return text

    fields = record["fields"]
    for item in fields.get("evidence", []):
        item["quote"] = swap(item["quote"])
    if "coin" in slots and "coin" in values:
        fields["assets_mentioned"] = [
            values["coin"] if a.upper() in (slots["coin"]["default"], "SOLANA") else a for a in fields.get("assets_mentioned", [])
        ]
    fields["summary_en"] = swap(fields.get("summary_en", ""), english=True)
    record["problems"] = [[swap(p) for p in round_] for round_ in record.get("problems", [])]
    return record


def evidence_problems(note: str, fields: dict) -> list[str]:
    """Every evidence quote must be found in the note (``quote_in_note``)."""
    return [f"{e['field']}: {e['quote']!r}" for e in fields.get("evidence", []) if not quote_in_note(note, e["quote"])]


# ---------------------------------------------------------------- candles

@dataclass
class Series:
    asset: str
    symbol: str
    opens: np.ndarray  # open_time_ms, ascending
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    index: dict[int, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.index = {int(t): i for i, t in enumerate(self.opens)}

    @property
    def first_ms(self) -> int:
        return int(self.opens[0])

    @property
    def last_ms(self) -> int:
        return int(self.opens[-1])

    def row(self, hour_ms: int) -> int | None:
        return self.index.get(int(hour_ms))

    def close_of(self, hour_ms: int) -> float | None:
        i = self.row(hour_ms)
        return None if i is None else float(self.close[i])

    def change(self, moment_ms: int, hours: int) -> float | None:
        """Prior change over ``hours`` hours for a moment (only closed candles)."""
        hour = moment_ms - moment_ms % HOUR_MS
        now = self.close_of(hour - HOUR_MS)
        then = self.close_of(hour - HOUR_MS - hours * HOUR_MS)
        if now is None or then is None or then <= 0:
            return None
        return now / then - 1.0


def load_series(store: CandleStore, asset: str, start: datetime, end: datetime) -> Series:
    """Binance ``<ASSET>USDT`` hourly candles over [start, end]; raises if Binance has none."""
    symbol = f"{asset}USDT"
    frame = store.ensure("binance", symbol, start, end)
    if frame.empty:
        raise ValueError(f"no binance candles for {symbol}")
    frame = frame.sort_values("open_time_ms")
    return Series(
        asset=asset,
        symbol=symbol,
        opens=frame["open_time_ms"].to_numpy(dtype=np.int64),
        high=frame["high"].to_numpy(dtype=float),
        low=frame["low"].to_numpy(dtype=float),
        close=frame["close"].to_numpy(dtype=float),
    )


def outcome(series: Series, moment: datetime, base: float, sign: float, now: datetime, days: int = HORIZON_DAYS) -> float | None:
    """The N-day score from ``base``; None when not due (outcomes.py's rule)."""
    target = moment + timedelta(days=days)
    latest = datetime.fromtimestamp(series.last_ms / 1000, tz=timezone.utc)
    if target > now or target > latest + timedelta(hours=1):
        return None
    target_ms = to_ms(target)
    later = series.close_of(target_ms - target_ms % HOUR_MS)
    if later is None:
        return None
    return sign * (later - base) / base


# ---------------------------------------------------------------- compatibility

def pct_value(sentence: dict, moves: dict[str, float | None]) -> str | None:
    """The filled 涨跌幅 for a pct slot, or None if it cannot be filled truthfully here."""
    spec = sentence["slots"].get("pct")
    if spec is None:
        return None
    move = moves.get(spec["window"])
    if move is None:
        return None
    rounded = round(move * 100)
    if (spec["sign"] == "up" and rounded < 2) or (spec["sign"] == "down" and rounded > -2):
        return None
    return f"{abs(rounded)}%"


def compatible(sentence: dict, moves: dict[str, float | None], has_asset: bool) -> bool:
    """Market wording agrees with the prior 7-day change; a pct slot can be filled; a coin slot has a coin."""
    if "coin" in sentence["slots"] and not has_asset:
        return False
    move7 = moves.get("7d")
    market = sentence["market"]
    if market != "any":
        if move7 is None:
            return False
        if market == "rise" and not move7 > 0:
            return False
        if market == "drop" and not move7 < 0:
            return False
    if sentence.get("min_move", 0) and (move7 is None or abs(move7) * 100 < sentence["min_move"]):
        return False
    if "pct" in sentence["slots"] and pct_value(sentence, moves) is None:
        return False
    return True


def iso_utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")
