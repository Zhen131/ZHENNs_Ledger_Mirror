"""What happened after each trade: the fixed-horizon score.

For every trade and every horizon N (days), the score is::

    score_N = (close at moment + N days − execution price) / execution price
              × (+1 for a buy, −1 for a sell)

A buy that rose scores positive; a sell after which the price fell also scores
positive. The price N days later is the close of the hourly candle that
contains that moment. Horizons that have not elapsed yet stay empty
("not due"). Fees are not deducted: they say nothing about the decision.

``market_N`` is the same move measured from the candle close at the moment of
the trade instead of the execution price, so the two can be compared.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import pandas as pd

from .backup import Backup
from .prices import CandleFetchError, CandleStore, Provider, coverage_window, market_symbol

DEFAULT_HORIZONS = (1, 7, 30, 60, 90, 120)


def provider_for(backup: Backup, asset_symbol: str, default: Provider = "binance") -> tuple[Provider, str]:
    mapped = backup.binance_symbol(asset_symbol)
    if mapped:
        return "binance", mapped
    return default, market_symbol(asset_symbol, default)


def ensure_candles(
    backup: Backup,
    trades: pd.DataFrame,
    store: CandleStore,
    horizons: tuple[int, ...] = DEFAULT_HORIZONS,
    provider_overrides: dict[str, Provider] | None = None,
) -> dict[str, tuple[Provider, str]]:
    """Fetch (or reuse) the candles every trade needs. Returns asset → market."""
    if trades.empty:
        return {}
    start, end = coverage_window(trades["moment_utc"], max(horizons))
    markets: dict[str, tuple[Provider, str]] = {}
    for asset in sorted(trades["asset_symbol"].unique()):
        override = (provider_overrides or {}).get(asset)
        if override:
            provider, symbol = override, market_symbol(asset, override)
        else:
            provider, symbol = provider_for(backup, asset)
        if getattr(store, "offline", False) and not store.has_cache(provider, symbol):
            # Offline: use whichever provider's cache exists (an earlier online run may have fallen back to OKX).
            other = ("okx", market_symbol(asset, "okx")) if provider == "binance" else ("binance", market_symbol(asset, "binance"))
            if store.has_cache(*other):
                provider, symbol = other
        try:
            store.ensure(provider, symbol, start, end)
        except CandleFetchError:
            if provider == "okx":
                raise
            # Binance does not list this asset (e.g. an exchange token); try OKX.
            provider, symbol = "okx", market_symbol(asset, "okx")
            store.ensure(provider, symbol, start, end)
        markets[asset] = (provider, symbol)
    return markets


def score_trades(
    trades: pd.DataFrame,
    store: CandleStore,
    markets: dict[str, tuple[Provider, str]],
    horizons: tuple[int, ...] = DEFAULT_HORIZONS,
    now: datetime | None = None,
) -> pd.DataFrame:
    """One row per trade with ``score_N`` and ``market_N`` columns per horizon."""
    now = now or datetime.now(timezone.utc)
    frame = trades.copy()
    frame["price_at_trade"] = [
        _nan_if_none(store.close_at(*markets[row.asset_symbol], row.moment_utc)) for row in frame.itertuples()
    ]
    for n in horizons:
        scores: list[float] = []
        moves: list[float] = []
        due: list[bool] = []
        for row in frame.itertuples():
            target = row.moment_utc + timedelta(days=n)
            provider, symbol = markets[row.asset_symbol]
            latest = store.latest_open(provider, symbol)
            is_due = target <= now and latest is not None and target <= latest + timedelta(hours=1)
            later = store.close_at(provider, symbol, target) if is_due else None
            due.append(bool(is_due and later is not None))
            if later is None:
                scores.append(math.nan)
                moves.append(math.nan)
                continue
            sign = 1.0 if row.type == "buy" else -1.0
            scores.append(sign * (later - row.price) / row.price)
            at_trade = row.price_at_trade
            moves.append((later - at_trade) / at_trade if at_trade else math.nan)
        frame[f"score_{n}d"] = scores
        frame[f"market_{n}d"] = moves
        frame[f"due_{n}d"] = due
    return frame


def outcome_summary(scored: pd.DataFrame, horizons: tuple[int, ...] = DEFAULT_HORIZONS) -> pd.DataFrame:
    """Counts, hit rate and mean score per horizon and trade type. No amounts."""
    rows = []
    for trade_type in ("buy", "sell"):
        subset = scored[scored["type"] == trade_type]
        for n in horizons:
            col = f"score_{n}d"
            values = subset[col].dropna()
            rows.append(
                {
                    "type": trade_type,
                    "horizon_days": n,
                    "trades": int(len(subset)),
                    "due": int(len(values)),
                    "hit_rate": float((values > 0).mean()) if len(values) else None,
                    "mean_score": float(values.mean()) if len(values) else None,
                    "median_score": float(values.median()) if len(values) else None,
                }
            )
    return pd.DataFrame(rows)


def _nan_if_none(value: float | None) -> float:
    return math.nan if value is None else value
