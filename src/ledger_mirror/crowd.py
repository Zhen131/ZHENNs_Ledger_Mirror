"""The crowd's mood (50A D-6, 54B): alternative.me's Crypto Fear & Greed Index — one number from 0 to
100 and one of five names a day, every day since 2018-02-01. It blends social media, search interest,
volatility and volume: somebody else has already measured the crowd, every day, in public.

- **Source**: ``GET https://api.alternative.me/fng/?limit=0`` — free, no key. Nothing from the ledger
  is sent: the request carries ``limit=0`` and nothing else. Only ``ledger-mirror crowd`` asks for it;
  the pages never go online.
- **Cache**: ``<data-dir>/crowd/fng_daily.csv`` with ``date, value, classification`` (the provider's
  own name for the level). ``--offline`` reads the cache only; no cache is not an error, just nothing.
- **Levels**: the five names the provider gives (Extreme Fear, Fear, Neutral, Greed, Extreme Greed),
  never a boundary of our own. ``i18n`` holds how each is shown: ``crowd.level.<level>``.
- **Days**: a trade or a diary entry gets the index of its **UTC** date (the provider's day starts at
  00:00 UTC); a date the index does not have is "none" and counted.

The mood is shown next to the facts; it never enters the fact sheet the model reads, the matching of
similar moments or the light.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

FNG_URL = "https://api.alternative.me/fng/"
CACHE_DIR = "crowd"
CACHE_FILE = "fng_daily.csv"
CACHE_COLUMNS = ["date", "value", "classification"]
LEVELS = ("extreme_fear", "fear", "neutral", "greed", "extreme_greed")  # low to high, as the provider orders them
PROVIDER_NAMES = {"Extreme Fear": "extreme_fear", "Fear": "fear", "Neutral": "neutral", "Greed": "greed", "Extreme Greed": "extreme_greed"}


class CrowdError(ValueError):
    """A payload or a cache file that is not what the index looks like."""


@dataclass(frozen=True)
class Mood:
    day: date  # the UTC date
    value: int  # 0-100
    level: str  # one of LEVELS


# ---------------------------------------------------------------- fetch, parse, cache


def fetch(get: Callable | None = None, timeout: float = 30.0) -> object:
    """The whole index in one request. ``get`` is ``requests.get`` unless a test gives another."""
    if get is None:
        import requests

        get = requests.get
    response = get(FNG_URL, params={"limit": 0}, timeout=timeout)
    response.raise_for_status()
    return response.json()


def parse(payload: object) -> pd.DataFrame:
    """The provider's JSON as the cache's rows, oldest first: ``date`` (UTC, ``YYYY-MM-DD``), ``value``,
    ``classification``. A day given twice keeps the last one."""
    if not isinstance(payload, Mapping) or not isinstance(payload.get("data"), list):
        raise CrowdError("expected an object with a 'data' list")
    rows = []
    for item in payload["data"]:
        try:
            value = int(item["value"])
            name = str(item["value_classification"])
            day = datetime.fromtimestamp(int(item["timestamp"]), tz=timezone.utc).date()
        except (KeyError, TypeError, ValueError) as error:
            raise CrowdError(f"unreadable entry {item!r}") from error
        if name not in PROVIDER_NAMES or not 0 <= value <= 100:
            raise CrowdError(f"unexpected entry {item!r}")
        rows.append({"date": day.isoformat(), "value": value, "classification": name})
    frame = pd.DataFrame(rows, columns=CACHE_COLUMNS)
    return frame.drop_duplicates("date", keep="last").sort_values("date", kind="stable").reset_index(drop=True)


def cache_path(data_dir: str | Path) -> Path:
    return Path(data_dir) / CACHE_DIR / CACHE_FILE


def write_cache(frame: pd.DataFrame, data_dir: str | Path) -> Path:
    path = cache_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame[CACHE_COLUMNS].to_csv(path, index=False)
    return path


def load_cache(data_dir: str | Path) -> pd.DataFrame | None:
    """The cached index, or None when there is no cache (not an error)."""
    path = cache_path(data_dir)
    if not path.is_file():
        return None
    frame = pd.read_csv(path, dtype={"date": str, "value": int, "classification": str})
    if list(frame.columns) != CACHE_COLUMNS or not frame["classification"].isin(list(PROVIDER_NAMES)).all():
        raise CrowdError(f"{path} is not a crowd cache")
    return frame


def update(data_dir: str | Path, offline: bool = False, get: Callable | None = None) -> pd.DataFrame | None:
    """Fetch the index and rewrite the cache; offline, only read the cache (None when there is none)."""
    if offline:
        return load_cache(data_dir)
    frame = parse(fetch(get))
    write_cache(frame, data_dir)
    return frame


def report(frame: pd.DataFrame | None, data_dir: str | Path, days: int = 7) -> str:
    """What ``ledger-mirror crowd`` prints: how many days, from when to when, the last few."""
    path = cache_path(data_dir)
    if frame is None or frame.empty:
        return f"crowd: no cache at {path}; run `ledger-mirror crowd` without --offline to fetch it"
    lines = [f"crowd: {len(frame)} days in {path}, {frame['date'].iloc[0]} to {frame['date'].iloc[-1]}", f"last {min(days, len(frame))} days:"]
    for row in frame.tail(days).itertuples():
        lines.append(f"  {row.date}  {row.value:>3}  {row.classification}")
    return "\n".join(lines)


# ---------------------------------------------------------------- the mood of a moment


class CrowdIndex:
    """The cached index by UTC date."""

    def __init__(self, frame: pd.DataFrame) -> None:
        self.by_day: dict[date, Mood] = {}
        for row in frame.itertuples():
            day = date.fromisoformat(str(row.date))
            self.by_day[day] = Mood(day=day, value=int(row.value), level=PROVIDER_NAMES[str(row.classification)])
        days = sorted(self.by_day)
        self.first: date | None = days[0] if days else None
        self.last: date | None = days[-1] if days else None

    def __len__(self) -> int:
        return len(self.by_day)

    def latest(self) -> Mood | None:
        return self.by_day.get(self.last) if self.last is not None else None

    def on(self, moment: datetime) -> Mood | None:
        """The mood of the UTC date containing ``moment``; None when the index has no such day."""
        if moment.tzinfo is None:
            raise ValueError("moment must be timezone-aware")
        return self.by_day.get(moment.astimezone(timezone.utc).date())


def load_index(data_dir: str | Path) -> CrowdIndex | None:
    frame = load_cache(data_dir)
    return CrowdIndex(frame) if frame is not None and not frame.empty else None


@dataclass
class CrowdMarks:
    """Every trade (or diary entry) with the mood of its UTC date; ``missing`` counts the ones without."""

    moods: dict[str, Mood | None] = field(default_factory=dict)

    @property
    def missing(self) -> int:
        return sum(1 for mood in self.moods.values() if mood is None)


def attach(index: CrowdIndex, moments: Mapping[str, datetime]) -> CrowdMarks:
    """Each id's mood by the UTC date of its moment."""
    return CrowdMarks(moods={key: index.on(moment) for key, moment in moments.items()})
