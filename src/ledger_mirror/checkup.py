"""The check-up: six behavioural indicators that need only the trade table
and hourly candles. No note is read here.

Every indicator returns ``{value, details, n, note, reference}``. Holdings
and average cost are replayed from *every* trade (``holdings.py``); trades
marked ``non_decision`` move the holdings but are never samples. The
30-day score used by A3 is the one from ``outcomes.py``.

| # | Indicator | Reference |
| --- | --- | --- |
| A1 | disposition effect (PGR − PLR) | Odean 1998 |
| A2 | monthly turnover, two definitions | 02A (month-end value) and Barber & Odean 2000 (÷2, month-start value) |
| A3 | chasing: buys in the asset's own top-10% 24-hour moves | Barber & Odean 2008 |
| A4 | adding after a loss: next buy's size after a losing vs a winning sale | Coval & Shumway 2005 |
| A5 | rank effect: is the sold asset the best or worst position | Hartzmark 2015 |
| A6 | repurchase within 90 days after a winning vs a losing sale, two definitions | Strahilevitz, Odean & Barber 2011 |
"""

from __future__ import annotations

import calendar
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd

from .disposition import compute_disposition
from .holdings import Position, market_value, replay_positions
from .prices import HOUR_MS, CandleStore, Provider, to_ms

SMALL_SAMPLE = "small sample"
CHASE_TOP_SHARE = 0.10
ADD_AFTER_WINDOW = timedelta(days=7)
REPURCHASE_WINDOW = timedelta(days=90)
LIQUIDATION_SHARE = 0.01


@dataclass
class Indicator:
    key: str
    name: str
    value: Any
    details: Any
    n: int
    note: str
    reference: str

    def as_dict(self) -> dict[str, Any]:
        return {"key": self.key, "name": self.name, "value": self.value, "details": self.details, "n": self.n, "note": self.note, "reference": self.reference}


def _decisions(frame: pd.DataFrame) -> pd.Series:
    if "non_decision" in frame:
        return ~frame["non_decision"].astype(bool)
    return pd.Series(True, index=frame.index)


def _month_key(occurred_at: str) -> str:
    return occurred_at[:7]


def _month_start_utc(key: str) -> datetime:
    year, month = int(key[:4]), int(key[5:7])
    return datetime(year, month, 1, tzinfo=timezone.utc)


def _month_end_utc(key: str) -> datetime:
    """The last hour of the month, UTC (the candle that closes the month)."""
    year, month = int(key[:4]), int(key[5:7])
    last_day = calendar.monthrange(year, month)[1]
    return datetime(year, month, last_day, 23, tzinfo=timezone.utc)


def _months_between(first: str, last: str) -> list[str]:
    keys = []
    year, month = int(first[:4]), int(first[5:7])
    while True:
        key = f"{year:04d}-{month:02d}"
        keys.append(key)
        if key >= last:
            break
        month += 1
        if month > 12:
            month, year = 1, year + 1
    return keys


# ---------------------------------------------------------------- A1

def disposition_indicator(trades: pd.DataFrame, store: CandleStore, markets: dict[str, tuple[Provider, str]]) -> Indicator:
    result = compute_disposition(trades, store, markets)
    note = SMALL_SAMPLE if result.sale_days < 10 else ""
    return Indicator(
        key="A1",
        name="disposition effect",
        value=result.disposition_effect,
        details={
            "pgr": result.pgr,
            "plr": result.plr,
            "realized_gains": result.realized_gains,
            "paper_gains": result.paper_gains,
            "realized_losses": result.realized_losses,
            "paper_losses": result.paper_losses,
            "positions_without_price": result.positions_without_price,
        },
        n=result.sale_days,
        note=note,
        reference="Odean 1998",
    )


# ---------------------------------------------------------------- A2

def turnover_indicator(
    trades: pd.DataFrame,
    store: CandleStore,
    markets: dict[str, tuple[Provider, str]],
    now: datetime | None = None,
) -> Indicator:
    now = now or datetime.now(timezone.utc)
    if trades.empty:
        return Indicator("A2", "monthly turnover", {"month_end": None, "barber_odean": None}, [], 0, "no trades", "Barber & Odean 2000")
    replay = replay_positions(trades)
    ordered = replay.ordered
    decision = _decisions(ordered)
    months = _months_between(_month_key(ordered["occurred_at"].iloc[0]), _month_key(ordered["occurred_at"].iloc[-1]))
    keys = ordered["occurred_at"].map(_month_key)
    rows: list[dict[str, Any]] = []
    skipped_no_price_assets = 0
    skipped_zero_value = {"month_end": 0, "barber_odean": 0}
    for key in months:
        in_month = keys == key
        volume = float(ordered.loc[in_month & decision, "total_value"].sum())
        # positions after the month's trades / before them (by local month key)
        end_count = int((keys <= key).sum())
        start_count = int((keys < key).sum())
        end_positions = replay.before[end_count] if end_count < len(replay.before) else replay.final
        start_positions = replay.before[start_count] if start_count < len(replay.before) else replay.final
        end_moment, unfinished = _month_end_utc(key), False
        if end_moment > now:
            end_moment, unfinished = now, True
        end_value, missing_end = market_value(end_positions, store, markets, end_moment, at_or_before=True)
        start_value, missing_start = market_value(start_positions, store, markets, _month_start_utc(key), at_or_before=True)
        skipped_no_price_assets += missing_end + missing_start
        month_end = volume / end_value if end_value > 0 else None
        barber_odean = (volume / 2.0) / start_value if start_value > 0 else None
        if month_end is None:
            skipped_zero_value["month_end"] += 1
        if barber_odean is None:
            skipped_zero_value["barber_odean"] += 1
        rows.append(
            {
                "month": key,
                "turnover_month_end": month_end,
                "turnover_barber_odean": barber_odean,
                "trades": int(in_month.sum()),
                "decision_trades": int((in_month & decision).sum()),
                "unfinished": unfinished,
            }
        )
    a = [r["turnover_month_end"] for r in rows if r["turnover_month_end"] is not None]
    b = [r["turnover_barber_odean"] for r in rows if r["turnover_barber_odean"] is not None]
    notes = []
    if rows and rows[-1]["unfinished"]:
        notes.append("last month unfinished (valued at the latest cached candle)")
    if skipped_zero_value["month_end"] or skipped_zero_value["barber_odean"]:
        notes.append(
            f"months skipped for zero holdings value: month-end {skipped_zero_value['month_end']}, "
            f"month-start {skipped_zero_value['barber_odean']}"
        )
    if skipped_no_price_assets:
        notes.append(f"asset-months skipped for lack of a price: {skipped_no_price_assets}")
    return Indicator(
        key="A2",
        name="monthly turnover",
        value={
            "month_end": (sum(a) / len(a)) if a else None,
            "barber_odean": (sum(b) / len(b)) if b else None,
        },
        details=rows,
        n=len(months),
        note="; ".join(notes),
        reference="Barber & Odean 2000",
    )


# ---------------------------------------------------------------- A3

def _hourly_returns_24h(frame: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """(open_time_ms, 24-hour return) for every candle with a candle exactly 24 hours earlier."""
    if frame.empty:
        return np.array([], dtype=np.int64), np.array([], dtype=float)
    opens = frame["open_time_ms"].to_numpy(dtype=np.int64)
    closes = frame["close"].to_numpy(dtype=float)
    lookup = pd.Series(closes, index=opens)
    earlier = lookup.reindex(opens - 24 * HOUR_MS).to_numpy()
    valid = ~np.isnan(earlier) & (earlier > 0)
    return opens[valid], closes[valid] / earlier[valid] - 1.0


def return_before(opens: np.ndarray, rets: np.ndarray, moment: datetime) -> float | None:
    """The 24-hour return of the last hourly candle that had closed before ``moment``.

    The candle containing a buy closes up to 59 minutes after it, so the
    "past 24 hours" are the 24 completed candles before the buy's hour:
    ``close(t − 1 h) ÷ close(t − 25 h) − 1`` with ``t`` the hour of the buy.
    None when that candle has no 24-hour return in the cache.
    """
    moment_ms = to_ms(moment)
    target = moment_ms - (moment_ms % HOUR_MS) - HOUR_MS
    hit = np.flatnonzero(opens == target)
    if len(hit) == 0:
        return None
    return float(rets[hit[0]])


def chasing_indicator(
    scored: pd.DataFrame,
    store: CandleStore,
    markets: dict[str, tuple[Provider, str]],
    top_share: float = CHASE_TOP_SHARE,
) -> Indicator:
    """A3. ``scored`` is the output of ``score_trades`` (needs ``score_30d``).

    Each decision buy's 24-hour move is the one of the last completed candle
    before it (``return_before``), ranked within every 24-hour move of the
    same asset over the whole candle cache.
    """
    decision = _decisions(scored)
    buys = scored[(scored["type"] == "buy") & decision]
    ranks: dict[Any, float] = {}
    returns_cache: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    no_return = 0
    for row in buys.itertuples():
        provider, symbol = markets[row.asset_symbol]
        if row.asset_symbol not in returns_cache:
            returns_cache[row.asset_symbol] = _hourly_returns_24h(store.load(provider, symbol))
        opens, rets = returns_cache[row.asset_symbol]
        if len(rets) == 0:
            no_return += 1
            continue
        r = return_before(opens, rets, row.moment_utc)
        if r is None:
            no_return += 1
            continue
        ranks[row.Index] = float((rets < r).sum() / len(rets))
    if not ranks:
        return Indicator("A3", "chasing", None, {}, 0, "no buy with a 24-hour return", "Barber & Odean 2008")
    rank_series = pd.Series(ranks)
    top = rank_series >= 1.0 - top_share
    score_col = "score_30d"
    scores = buys.loc[rank_series.index, score_col] if score_col in buys else pd.Series(dtype=float)
    top_scores = scores[top[scores.index]].dropna() if len(scores) else pd.Series(dtype=float)
    rest_scores = scores[~top[scores.index]].dropna() if len(scores) else pd.Series(dtype=float)
    n = len(rank_series)
    notes = []
    if n < 30:
        notes.append(SMALL_SAMPLE)
    if no_return:
        notes.append(f"{no_return} buys skipped for lack of a 24-hour return")
    return Indicator(
        key="A3",
        name="chasing",
        value={
            "share_in_top_10pct": float(top.mean()),
            "baseline": top_share,
            "mean_score_30d_top": float(top_scores.mean()) if len(top_scores) else None,
            "mean_score_30d_rest": float(rest_scores.mean()) if len(rest_scores) else None,
        },
        details={
            "buys_in_top": int(top.sum()),
            "scored_top": int(len(top_scores)),
            "scored_rest": int(len(rest_scores)),
            "percentile_ranks": {str(k): v for k, v in ranks.items()},
        },
        n=n,
        note="; ".join(notes),
        reference="Barber & Odean 2008",
    )


# ---------------------------------------------------------------- shared for A4 / A5 / A6

def _sale_outcome(position: Position | None, price: float) -> str | None:
    """'gain' / 'loss' relative to average cost; None without a cost basis."""
    if position is None or position.quantity <= 0 or position.average_cost <= 0:
        return None
    return "gain" if price > position.average_cost else "loss"


# ---------------------------------------------------------------- A4

def add_after_loss_indicator(
    trades: pd.DataFrame,
    store: CandleStore,
    markets: dict[str, tuple[Provider, str]],
    window: timedelta = ADD_AFTER_WINDOW,
) -> Indicator:
    replay = replay_positions(trades)
    ordered = replay.ordered.reset_index(drop=True)
    decision = _decisions(ordered)
    pairs: dict[int, tuple[int, str]] = {}  # buy position -> (sell position, outcome); last sell wins
    no_basis, no_buy = 0, 0
    for sell_pos in np.flatnonzero((ordered["type"] == "sell").to_numpy() & decision.to_numpy()):
        sell = ordered.iloc[sell_pos]
        outcome = _sale_outcome(replay.before[sell_pos].get(sell["asset_symbol"]), float(sell["price"]))
        if outcome is None:
            no_basis += 1
            continue
        later = ordered.iloc[sell_pos + 1 :]
        candidates = later[(later["type"] == "buy") & decision.iloc[sell_pos + 1 :] & (later["moment_utc"] <= sell["moment_utc"] + window)]
        if candidates.empty:
            no_buy += 1
            continue
        buy_pos = int(candidates.index[0])
        pairs[buy_pos] = (int(sell_pos), outcome)
    ratios: dict[str, list[float]] = {"loss": [], "gain": []}
    zero_value, missing_prices = 0, 0
    for buy_pos, (_, outcome) in sorted(pairs.items()):
        buy = ordered.iloc[buy_pos]
        value, missing = market_value(replay.before[buy_pos], store, markets, buy["moment_utc"])
        missing_prices += missing
        if value <= 0:
            zero_value += 1
            continue
        ratios[outcome].append(float(buy["total_value"]) / value)
    notes = []
    if no_basis:
        notes.append(f"{no_basis} sells skipped without a cost basis")
    if no_buy:
        notes.append(f"{no_buy} sells with no decision buy within {window.days} days")
    if zero_value:
        notes.append(f"{zero_value} buys skipped: holdings worth nothing at that moment")
    if missing_prices:
        notes.append(f"{missing_prices} held assets lacked a price at a buy moment")
    n_loss, n_gain = len(ratios["loss"]), len(ratios["gain"])
    return Indicator(
        key="A4",
        name="adding after a loss",
        value={
            "after_loss": (sum(ratios["loss"]) / n_loss) if n_loss >= 5 else None,
            "after_gain": (sum(ratios["gain"]) / n_gain) if n_gain >= 5 else None,
        },
        details={"n_after_loss": n_loss, "n_after_gain": n_gain, "ratios_after_loss": ratios["loss"], "ratios_after_gain": ratios["gain"]},
        n=n_loss + n_gain,
        note="; ".join(notes),
        reference="Coval & Shumway 2005",
    )


# ---------------------------------------------------------------- A5

def rank_effect_indicator(
    trades: pd.DataFrame,
    store: CandleStore,
    markets: dict[str, tuple[Provider, str]],
    min_positions: int = 3,
) -> Indicator:
    replay = replay_positions(trades)
    ordered = replay.ordered.reset_index(drop=True)
    decision = _decisions(ordered)
    extremes: list[bool] = []
    baselines: list[float] = []
    too_few, sold_without_price, no_basis = 0, 0, 0
    for sell_pos in np.flatnonzero((ordered["type"] == "sell").to_numpy() & decision.to_numpy()):
        sell = ordered.iloc[sell_pos]
        positions = replay.before[sell_pos]
        held = {asset: p for asset, p in positions.items() if p.quantity > 0 and p.average_cost > 0}
        if sell["asset_symbol"] not in held:
            no_basis += 1
            continue
        returns: dict[str, float] = {}
        for asset, position in held.items():
            close = store.close_at(*markets[asset], sell["moment_utc"])
            if close is None:
                continue
            returns[asset] = close / position.average_cost - 1.0
        if sell["asset_symbol"] not in returns:
            sold_without_price += 1
            continue
        if len(returns) < min_positions:
            too_few += 1
            continue
        own = returns[sell["asset_symbol"]]
        others = [r for asset, r in returns.items() if asset != sell["asset_symbol"]]
        extremes.append(own >= max(others) or own <= min(others))
        baselines.append(2.0 / len(returns))
    n = len(extremes)
    notes = []
    if n < 10:
        notes.append(SMALL_SAMPLE)
    if too_few:
        notes.append(f"{too_few} sells skipped with fewer than {min_positions} positions held")
    if sold_without_price:
        notes.append(f"{sold_without_price} sells skipped: no price for the sold asset")
    if no_basis:
        notes.append(f"{no_basis} sells skipped without a cost basis")
    return Indicator(
        key="A5",
        name="rank effect",
        value={"share_extreme": (sum(extremes) / n) if n else None, "baseline": (sum(baselines) / n) if n else None},
        details={"extreme": int(sum(extremes)), "sells_considered": n},
        n=n,
        note="; ".join(notes),
        reference="Hartzmark 2015",
    )


# ---------------------------------------------------------------- A6

def repurchase_indicator(
    trades: pd.DataFrame,
    window: timedelta = REPURCHASE_WINDOW,
    now: datetime | None = None,
    liquidation_share: float = LIQUIDATION_SHARE,
) -> Indicator:
    now = now or datetime.now(timezone.utc)
    replay = replay_positions(trades)
    ordered = replay.ordered.reset_index(drop=True)
    decision = _decisions(ordered)
    any_sale: dict[str, list[bool]] = {"gain": [], "loss": []}
    liquidation: dict[str, list[bool]] = {"gain": [], "loss": []}
    unmatured, no_basis = 0, 0
    for sell_pos in np.flatnonzero((ordered["type"] == "sell").to_numpy() & decision.to_numpy()):
        sell = ordered.iloc[sell_pos]
        if sell["moment_utc"] + window > now:
            unmatured += 1
            continue
        before = replay.before[sell_pos].get(sell["asset_symbol"])
        outcome = _sale_outcome(before, float(sell["price"]))
        if outcome is None:
            no_basis += 1
            continue
        after = replay.before[sell_pos + 1] if sell_pos + 1 < len(replay.before) else replay.final
        after_quantity = after.get(sell["asset_symbol"], Position(0.0, 0.0)).quantity
        later = ordered.iloc[sell_pos + 1 :]
        bought_back = bool(
            (
                (later["type"] == "buy")
                & decision.iloc[sell_pos + 1 :]
                & (later["asset_symbol"] == sell["asset_symbol"])
                & (later["moment_utc"] <= sell["moment_utc"] + window)
            ).any()
        )
        any_sale[outcome].append(bought_back)
        if after_quantity < before.quantity * liquidation_share:
            liquidation[outcome].append(bought_back)

    def share(values: list[bool]) -> float | None:
        return (sum(values) / len(values)) if values else None

    n_any = len(any_sale["gain"]) + len(any_sale["loss"])
    n_liq = len(liquidation["gain"]) + len(liquidation["loss"])
    notes = []
    if n_any < 10:
        notes.append(SMALL_SAMPLE)
    if unmatured:
        notes.append(f"{unmatured} sells not yet {window.days} days old")
    if no_basis:
        notes.append(f"{no_basis} sells skipped without a cost basis")
    return Indicator(
        key="A6",
        name="repurchase after a sale",
        value={
            "any_sale": {"after_gain": share(any_sale["gain"]), "after_loss": share(any_sale["loss"])},
            "liquidation": {"after_gain": share(liquidation["gain"]), "after_loss": share(liquidation["loss"])},
        },
        details={
            "any_sale": {"n_gain": len(any_sale["gain"]), "n_loss": len(any_sale["loss"])},
            "liquidation": {"n_gain": len(liquidation["gain"]), "n_loss": len(liquidation["loss"])},
        },
        n=n_any,
        note="; ".join(notes),
        reference="Strahilevitz, Odean & Barber 2011",
    )


# ---------------------------------------------------------------- all six

def compute_checkup(
    scored: pd.DataFrame,
    store: CandleStore,
    markets: dict[str, tuple[Provider, str]],
    now: datetime | None = None,
) -> dict[str, Indicator]:
    """``scored`` is the trade table after ``score_trades`` (with ``score_30d``)."""
    now = now or datetime.now(timezone.utc)
    return {
        "A1": disposition_indicator(scored, store, markets),
        "A2": turnover_indicator(scored, store, markets, now=now),
        "A3": chasing_indicator(scored, store, markets),
        "A4": add_after_loss_indicator(scored, store, markets),
        "A5": rank_effect_indicator(scored, store, markets),
        "A6": repurchase_indicator(scored, now=now),
    }


def fmt_value(value: Any) -> str:
    """How a reading is printed everywhere: three decimals with a sign, a dash for None."""
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:+.3f}" if abs(value) < 10 else f"{value:.2f}"
    return str(value)


def checkup_report(indicators: dict[str, Indicator]) -> str:
    """Screen 1: one block per indicator, ratios and counts only."""
    lines = []
    a1 = indicators["A1"]
    lines.append(f"A1 {a1.name}: {fmt_value(a1.value)}  (PGR {fmt_value(a1.details['pgr'])}, PLR {fmt_value(a1.details['plr'])})  n={a1.n} sale days  [{a1.reference}] {a1.note}")
    a2 = indicators["A2"]
    lines.append(
        f"A2 {a2.name}: month-end definition {fmt_value(a2.value['month_end'])}, Barber-Odean definition {fmt_value(a2.value['barber_odean'])}  "
        f"n={a2.n} months  [{a2.reference}] {a2.note}"
    )
    for row in a2.details:
        lines.append(
            f"     {row['month']}: month-end {fmt_value(row['turnover_month_end'])}  barber-odean {fmt_value(row['turnover_barber_odean'])}  "
            f"trades {row['trades']} (decisions {row['decision_trades']}){'  unfinished' if row['unfinished'] else ''}"
        )
    a3 = indicators["A3"]
    if a3.value:
        lines.append(
            f"A3 {a3.name}: {a3.value['share_in_top_10pct']:.1%} of decision buys fell in the asset's top 10% of 24-hour moves (baseline {a3.value['baseline']:.0%}); "
            f"mean 30-day score of those {fmt_value(a3.value['mean_score_30d_top'])} vs the rest {fmt_value(a3.value['mean_score_30d_rest'])}  "
            f"n={a3.n} buys  [{a3.reference}] {a3.note}"
        )
    else:
        lines.append(f"A3 {a3.name}: not computable  [{a3.reference}] {a3.note}")
    a4 = indicators["A4"]
    lines.append(
        f"A4 {a4.name}: next buy as a share of holdings — after a loss {fmt_value(a4.value['after_loss'])} (n={a4.details['n_after_loss']}), "
        f"after a gain {fmt_value(a4.value['after_gain'])} (n={a4.details['n_after_gain']})  [{a4.reference}] {a4.note}"
    )
    a5 = indicators["A5"]
    lines.append(
        f"A5 {a5.name}: sold the best or worst position {fmt_value(a5.value['share_extreme'])} of the time vs baseline {fmt_value(a5.value['baseline'])}  "
        f"n={a5.n} sells  [{a5.reference}] {a5.note}"
    )
    a6 = indicators["A6"]
    v, d = a6.value, a6.details
    lines.append(
        f"A6 {a6.name}: any sale — bought back after a gain {fmt_value(v['any_sale']['after_gain'])} (n={d['any_sale']['n_gain']}), "
        f"after a loss {fmt_value(v['any_sale']['after_loss'])} (n={d['any_sale']['n_loss']}); "
        f"liquidations — after a gain {fmt_value(v['liquidation']['after_gain'])} (n={d['liquidation']['n_gain']}), "
        f"after a loss {fmt_value(v['liquidation']['after_loss'])} (n={d['liquidation']['n_loss']})  [{a6.reference}] {a6.note}"
    )
    return "\n".join(lines)


def flatten_numbers(indicators: dict[str, Indicator]) -> dict[str, float]:
    """Every numeric leaf of value/details/n, keyed by path. For comparing two runs."""
    out: dict[str, float] = {}

    def walk(prefix: str, node: Any) -> None:
        if isinstance(node, bool):
            out[prefix] = float(node)
        elif isinstance(node, (int, float)) and not (isinstance(node, float) and math.isnan(node)):
            out[prefix] = float(node)
        elif isinstance(node, dict):
            for key, child in node.items():
                walk(f"{prefix}.{key}", child)
        elif isinstance(node, (list, tuple)):
            for index, child in enumerate(node):
                walk(f"{prefix}[{index}]", child)

    for key, indicator in indicators.items():
        walk(f"{key}.value", indicator.value)
        walk(f"{key}.details", indicator.details)
        out[f"{key}.n"] = float(indicator.n)
    return out


def compare_checkups(left: dict[str, Indicator], right: dict[str, Indicator], rel_tol: float = 1e-6, abs_tol: float = 1e-9) -> tuple[float, list[str]]:
    """Max relative difference over all numeric leaves, and the keys outside tolerance."""
    a, b = flatten_numbers(left), flatten_numbers(right)
    if set(a) != set(b):
        missing = sorted(set(a) ^ set(b))
        return math.inf, [f"present on one side only: {m}" for m in missing[:20]]
    worst, bad = 0.0, []
    for key in a:
        x, y = a[key], b[key]
        diff = abs(x - y)
        rel = diff / max(abs(x), abs(y)) if max(abs(x), abs(y)) > 0 else 0.0
        worst = max(worst, rel)
        if diff > abs_tol and rel > rel_tol:
            bad.append(f"{key}: {x!r} vs {y!r}")
    return worst, bad
