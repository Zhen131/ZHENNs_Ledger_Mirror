"""Public hourly candles, fetched once and cached as CSV.

Two providers are supported: Binance (primary; the ledger already maps assets
to Binance symbols) and OKX (fallback for assets Binance does not list). Only
the asset symbol and a time range leave the machine; nothing from the ledger
is sent anywhere.

Cache layout: ``<data_dir>/candles/<provider>_<SYMBOL>_1h.csv`` with columns
``open_time_ms, open, high, low, close, volume`` sorted ascending.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterable, Literal

import pandas as pd
import requests

Provider = Literal["binance", "okx"]

HOUR_MS = 3_600_000
CANDLE_COLUMNS = ["open_time_ms", "open", "high", "low", "close", "volume"]

BINANCE_KLINES = "https://api.binance.com/api/v3/klines"
OKX_HISTORY_CANDLES = "https://www.okx.com/api/v5/market/history-candles"


class CandleFetchError(RuntimeError):
    """The provider did not return usable candles."""


def to_ms(moment: datetime) -> int:
    if moment.tzinfo is None:
        raise ValueError("moment must be timezone-aware")
    return int(moment.astimezone(timezone.utc).timestamp() * 1000)


def from_ms(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc)


def market_symbol(asset_symbol: str, provider: Provider) -> str:
    if provider == "binance":
        return f"{asset_symbol}USDT"
    return f"{asset_symbol}-USDT"


@dataclass
class HttpSession:
    """A thin requests wrapper with a fixed pause between calls."""

    pause_seconds: float = 0.15
    timeout_seconds: float = 20.0
    session: requests.Session | None = None

    def get_json(self, url: str, params: dict) -> object:
        session = self.session or requests.Session()
        last_error: Exception | None = None
        for attempt in range(4):
            try:
                response = session.get(url, params=params, timeout=self.timeout_seconds)
                if response.status_code == 429:
                    time.sleep(2.0 * (attempt + 1))
                    continue
                if response.status_code == 400:
                    raise CandleFetchError(f"GET {url} rejected: {response.text[:200]}")
                response.raise_for_status()
                time.sleep(self.pause_seconds)
                return response.json()
            except requests.RequestException as error:
                last_error = error
                time.sleep(1.0 * (attempt + 1))
        raise CandleFetchError(f"GET {url} failed: {last_error}")


def fetch_binance_hourly(
    symbol: str, start: datetime, end: datetime, http: HttpSession | None = None
) -> pd.DataFrame:
    """All 1h candles with open time in [start, end]."""
    http = http or HttpSession()
    rows: list[list] = []
    cursor = to_ms(start) - (to_ms(start) % HOUR_MS)
    end_ms = to_ms(end)
    while cursor <= end_ms:
        payload = http.get_json(
            BINANCE_KLINES,
            {
                "symbol": symbol,
                "interval": "1h",
                "startTime": cursor,
                "endTime": end_ms,
                "limit": 1000,
            },
        )
        if not isinstance(payload, list):
            raise CandleFetchError(f"binance returned {payload!r} for {symbol}")
        if not payload:
            break
        for item in payload:
            rows.append([int(item[0]), *(float(x) for x in item[1:6])])
        last_open = int(payload[-1][0])
        if last_open <= cursor - HOUR_MS and len(payload) < 1000:
            break
        cursor = last_open + HOUR_MS
        if len(payload) < 1000:
            break
    return _frame(rows)


def fetch_okx_hourly(
    inst_id: str, start: datetime, end: datetime, http: HttpSession | None = None
) -> pd.DataFrame:
    """All 1H candles with open time in [start, end]. OKX pages backwards."""
    http = http or HttpSession(pause_seconds=0.12)
    rows: list[list] = []
    start_ms = to_ms(start) - (to_ms(start) % HOUR_MS)
    after = to_ms(end) + HOUR_MS
    while True:
        payload = http.get_json(
            OKX_HISTORY_CANDLES,
            {"instId": inst_id, "bar": "1H", "after": after, "limit": 100},
        )
        if not isinstance(payload, dict) or payload.get("code") != "0":
            raise CandleFetchError(f"okx returned {payload!r} for {inst_id}")
        data = payload.get("data") or []
        if not data:
            break
        for item in data:
            open_ms = int(item[0])
            if open_ms < start_ms:
                continue
            rows.append([open_ms, *(float(x) for x in item[1:6])])
        oldest = int(data[-1][0])
        if oldest <= start_ms:
            break
        after = oldest
    return _frame(rows)


def _frame(rows: Iterable[list]) -> pd.DataFrame:
    frame = pd.DataFrame(list(rows), columns=CANDLE_COLUMNS)
    if frame.empty:
        return frame
    frame = frame.drop_duplicates("open_time_ms").sort_values("open_time_ms")
    return frame.reset_index(drop=True)


Fetcher = Callable[[str, datetime, datetime], pd.DataFrame]


class CandleStore:
    """Hourly candles per (provider, market symbol), cached under data_dir."""

    def __init__(
        self,
        data_dir: str | Path,
        fetchers: dict[Provider, Fetcher] | None = None,
        offline: bool = False,
    ) -> None:
        self.dir = Path(data_dir) / "candles"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.fetchers: dict[Provider, Fetcher] = fetchers or {
            "binance": fetch_binance_hourly,
            "okx": fetch_okx_hourly,
        }
        self.offline = offline
        self.gaps: list[tuple[Provider, str, datetime, datetime | None]] = []  # (provider, symbol, wanted end, cached end)
        self._frames: dict[tuple[Provider, str], pd.DataFrame] = {}

    def path(self, provider: Provider, symbol: str) -> Path:
        return self.dir / f"{provider}_{symbol}_1h.csv"

    def load(self, provider: Provider, symbol: str) -> pd.DataFrame:
        key = (provider, symbol)
        if key not in self._frames:
            path = self.path(provider, symbol)
            if path.exists():
                self._frames[key] = pd.read_csv(path)
            else:
                self._frames[key] = pd.DataFrame(columns=CANDLE_COLUMNS)
        return self._frames[key]

    def ensure(
        self, provider: Provider, symbol: str, start: datetime, end: datetime
    ) -> pd.DataFrame:
        """Make sure the cache covers [start, end]; fetch the missing part.

        Offline, nothing is fetched: the cache is used as it is and the gap
        is recorded in ``gaps`` (a moment past the cached end is simply "not
        due" to every caller).
        """
        frame = self.load(provider, symbol)
        start_ms = to_ms(start) - (to_ms(start) % HOUR_MS)
        end_ms = to_ms(end)
        need_fetch = frame.empty
        if not frame.empty:
            have_start = int(frame["open_time_ms"].min())
            have_end = int(frame["open_time_ms"].max())
            need_fetch = start_ms < have_start or end_ms - HOUR_MS > have_end
        if need_fetch and self.offline:
            cached_end = None if frame.empty else from_ms(int(frame["open_time_ms"].max()))
            self.gaps.append((provider, symbol, end, cached_end))
            return frame
        if need_fetch:
            fetch_start = start if frame.empty else min(start, from_ms(int(frame["open_time_ms"].min())))
            fetched = self.fetchers[provider](symbol, fetch_start, end)
            frame = _frame(pd.concat([frame, fetched]).values.tolist()) if not frame.empty else fetched
            self._frames[(provider, symbol)] = frame
            frame.to_csv(self.path(provider, symbol), index=False)
        return frame

    def has_cache(self, provider: Provider, symbol: str) -> bool:
        return self.path(provider, symbol).exists()

    def offline_note(self) -> str:
        """One line per asset whose cache stops before what was asked for."""
        if not self.gaps:
            return "offline: every candle range is covered by the cache"
        parts = []
        for provider, symbol, wanted, cached in self.gaps:
            have = "no candles at all" if cached is None else f"cache ends {cached:%Y-%m-%d %H:%M} UTC"
            parts.append(f"{provider} {symbol}: {have}, wanted up to {wanted:%Y-%m-%d %H:%M} UTC")
        return "offline: not fetching; moments past the cached end count as not due — " + "; ".join(parts)

    def close_at(self, provider: Provider, symbol: str, moment: datetime) -> float | None:
        """Close of the hourly candle containing ``moment``; None if not cached."""
        frame = self.load(provider, symbol)
        if frame.empty:
            return None
        target = to_ms(moment) - (to_ms(moment) % HOUR_MS)
        hit = frame.loc[frame["open_time_ms"] == target, "close"]
        if hit.empty:
            return None
        return float(hit.iloc[0])

    def close_before(self, provider: Provider, symbol: str, moment: datetime) -> float | None:
        """Close of the last hourly candle that opened at or before ``moment``."""
        frame = self.load(provider, symbol)
        if frame.empty:
            return None
        target = to_ms(moment)
        earlier = frame.loc[frame["open_time_ms"] <= target, ["open_time_ms", "close"]]
        if earlier.empty:
            return None
        return float(earlier.loc[earlier["open_time_ms"].idxmax(), "close"])

    def latest_open(self, provider: Provider, symbol: str) -> datetime | None:
        frame = self.load(provider, symbol)
        if frame.empty:
            return None
        return from_ms(int(frame["open_time_ms"].max()))


def coverage_window(moments: Iterable[datetime], max_horizon_days: int) -> tuple[datetime, datetime]:
    """The candle range needed to score every moment at every horizon."""
    moments = list(moments)
    start = min(moments) - timedelta(days=1)
    end = min(max(moments) + timedelta(days=max_horizon_days + 1), datetime.now(timezone.utc))
    return start, end
