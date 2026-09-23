from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from ledger_mirror.backup import load_backup, trades_frame
from ledger_mirror.prices import CANDLE_COLUMNS, HOUR_MS, CandleStore, to_ms

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "sample_backup.json"


@pytest.fixture
def sample_backup():
    return load_backup(SAMPLE)


@pytest.fixture
def sample_trades(sample_backup):
    return trades_frame(sample_backup)


def linear_candles(symbol: str, start: datetime, end: datetime) -> pd.DataFrame:
    """Fake hourly candles whose close rises by 1 per hour from 1000.

    The value at hour h since the epoch is 1000 + (h - h0), so tests can
    predict prices exactly.
    """
    start_ms = to_ms(start) - (to_ms(start) % HOUR_MS)
    end_ms = to_ms(end)
    rows = []
    cursor = start_ms
    while cursor <= end_ms:
        hours = cursor // HOUR_MS
        close = 1000.0 + (hours - 490_000)
        rows.append([cursor, close, close, close, close, 1.0])
        cursor += HOUR_MS
    return pd.DataFrame(rows, columns=CANDLE_COLUMNS)


class CountingFetcher:
    def __init__(self, frame_fn):
        self.frame_fn = frame_fn
        self.calls = 0

    def __call__(self, symbol, start, end):
        self.calls += 1
        return self.frame_fn(symbol, start, end)


@pytest.fixture
def fake_store(tmp_path):
    fetcher = CountingFetcher(linear_candles)
    store = CandleStore(tmp_path, fetchers={"binance": fetcher, "okx": fetcher})
    store.fetcher = fetcher
    return store


def utc(year, month, day, hour=0, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


def make_trades(rows):
    """rows: (id, moment_utc, type, asset, quantity, price)"""
    frame = pd.DataFrame(
        [
            {
                "trade_id": r[0],
                "occurred_at": r[1].isoformat(),
                "occurred_time_zone": "UTC",
                "time_precision": "second",
                "moment_utc": r[1],
                "type": r[2],
                "asset_symbol": r[3],
                "quantity": float(r[4]),
                "price": float(r[5]),
                "total_value": float(r[4]) * float(r[5]),
                "fee": 0.0,
                "fee_currency": "USDT",
                "platform": None,
                "has_raw_text": False,
                "has_note": False,
                "raw_text": None,
                "note": None,
                "words": None,
                "has_words": False,
            }
            for r in rows
        ]
    )
    return frame.sort_values("moment_utc").reset_index(drop=True)


def write_cached_candles(data_dir: Path, assets, start: datetime, end: datetime) -> Path:
    """The linear fake candles written as the cache ``CandleStore`` reads, so a command run with
    ``--offline`` scores without fetching. Everything after ``end`` counts as not due."""
    folder = Path(data_dir) / "candles"
    folder.mkdir(parents=True, exist_ok=True)
    for asset in assets:
        linear_candles(f"{asset}USDT", start, end).to_csv(folder / f"binance_{asset}USDT_1h.csv", index=False)
    return folder
