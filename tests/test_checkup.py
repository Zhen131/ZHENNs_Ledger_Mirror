"""Six indicators, each on a hand-built ledger with the linear fake candles
(close = 1000 + hours since a fixed origin, so every price is predictable)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from ledger_mirror.checkup import (
    _hourly_returns_24h,
    add_after_loss_indicator,
    chasing_indicator,
    compare_checkups,
    compute_checkup,
    disposition_indicator,
    flatten_numbers,
    rank_effect_indicator,
    repurchase_indicator,
    return_before,
    turnover_indicator,
)
from ledger_mirror.outcomes import ensure_candles, score_trades
from ledger_mirror.prices import HOUR_MS, to_ms
from tests.conftest import make_trades, utc


def fake_close(moment) -> float:
    return 1000.0 + (to_ms(moment) // HOUR_MS - 490_000)


def markets_for(*assets):
    return {a: ("binance", f"{a}USDT") for a in assets}


def ensure(store, markets, start, end):
    for provider, symbol in markets.values():
        store.ensure(provider, symbol, start, end)


def test_a2_turnover_two_definitions(fake_store):
    trades = make_trades(
        [
            ("b1", utc(2026, 1, 10, 10), "buy", "BTC", 1, 100.0),  # total_value 100
            ("s1", utc(2026, 2, 10, 10), "sell", "BTC", 0.5, 200.0),  # total_value 100
        ]
    )
    markets = markets_for("BTC")
    ensure(fake_store, markets, utc(2026, 1, 1), utc(2026, 3, 31))
    result = turnover_indicator(trades, fake_store, markets, now=utc(2026, 3, 15))
    jan, feb = result.details
    assert [r["month"] for r in result.details] == ["2026-01", "2026-02"] and result.n == 2
    assert jan["turnover_month_end"] == pytest.approx(100.0 / (1.0 * fake_close(utc(2026, 1, 31, 23))))
    assert jan["turnover_barber_odean"] is None  # nothing held at the start of January
    assert feb["turnover_month_end"] == pytest.approx(100.0 / (0.5 * fake_close(utc(2026, 2, 28, 23))))
    assert feb["turnover_barber_odean"] == pytest.approx(50.0 / (1.0 * fake_close(utc(2026, 2, 1, 0))))
    assert result.value["month_end"] == pytest.approx((jan["turnover_month_end"] + feb["turnover_month_end"]) / 2)
    assert result.value["barber_odean"] == pytest.approx(feb["turnover_barber_odean"])
    assert "month-start 1" in result.note and not feb["unfinished"]


def test_a2_unfinished_month_uses_latest_candle_and_ignores_non_decisions(fake_store):
    trades = make_trades(
        [
            ("b1", utc(2026, 1, 10, 10), "buy", "BTC", 1, 100.0),
            ("task", utc(2026, 1, 12, 10), "buy", "BTC", 1, 100.0),
        ]
    )
    trades["non_decision"] = [False, True]
    markets = markets_for("BTC")
    ensure(fake_store, markets, utc(2026, 1, 1), utc(2026, 1, 20))
    result = turnover_indicator(trades, fake_store, markets, now=utc(2026, 1, 20))
    (jan,) = result.details
    assert jan["unfinished"] and "unfinished" in result.note
    assert jan["decision_trades"] == 1 and jan["trades"] == 2
    latest = fake_store.latest_open("binance", "BTCUSDT")
    assert jan["turnover_month_end"] == pytest.approx(100.0 / (2.0 * fake_close(latest)))  # both buys held, one counted


def test_a3_chasing_ranks_a_buy_within_its_assets_own_24h_moves(fake_store):
    trades = make_trades(
        [
            ("early", utc(2026, 1, 2, 12), "buy", "BTC", 1, 1000.0),  # among the very first 24h returns: top
            ("task", utc(2026, 1, 2, 13), "buy", "BTC", 1, 1000.0),
            ("later", utc(2026, 4, 1, 12), "buy", "BTC", 1, 1000.0),
        ]
    )
    trades["non_decision"] = [False, True, False]
    markets = markets_for("BTC")
    ensure(fake_store, markets, utc(2026, 1, 1), utc(2026, 6, 1))
    scored = score_trades(trades, fake_store, markets, horizons=(30,), now=utc(2026, 6, 1))
    result = chasing_indicator(scored, fake_store, markets)
    assert result.n == 2 and result.details["buys_in_top"] == 1
    assert result.value["share_in_top_10pct"] == 0.5 and result.value["baseline"] == 0.10
    assert result.details["percentile_ranks"]["0"] > 0.99  # 'early' sorts first
    assert result.value["mean_score_30d_top"] == pytest.approx(scored.loc[0, "score_30d"])
    assert result.value["mean_score_30d_rest"] == pytest.approx(scored.loc[2, "score_30d"])
    assert "small sample" in result.note


def test_a3_takes_the_last_completed_candle_before_the_buy(fake_store):
    """With the linear candles the 24-hour return of the candle opening at T is
    24 / (close(T) − 24), falling hour by hour, so every rank is predictable."""
    markets = markets_for("BTC")
    ensure(fake_store, markets, utc(2026, 1, 1), utc(2026, 1, 3))  # 49 candles; the last 25 have a 24-hour return
    opens, rets = _hourly_returns_24h(fake_store.load("binance", "BTCUSDT"))
    assert len(rets) == 25
    buy_at = utc(2026, 1, 2, 5, 30)
    previous = utc(2026, 1, 2, 4)  # opened at 04:00, closed at 05:00: the last completed candle before 05:30
    r = return_before(opens, rets, buy_at)
    assert r == pytest.approx(fake_close(previous) / fake_close(previous - timedelta(hours=24)) - 1)
    containing = utc(2026, 1, 2, 5)  # still open at 05:30: must not be used
    assert r != pytest.approx(fake_close(containing) / fake_close(containing - timedelta(hours=24)) - 1)
    assert return_before(opens, rets, utc(2026, 1, 2, 0, 10)) is None  # 23:00 the day before has no 24-hour return yet
    # through the indicator: 20 of the 25 returns are smaller than the 04:00 one (19 would be smaller than the 05:00 one)
    trades = make_trades([("b", buy_at, "buy", "BTC", 1, 1000.0)])
    scored = score_trades(trades, fake_store, markets, horizons=(30,), now=utc(2026, 3, 1))
    result = chasing_indicator(scored, fake_store, markets)
    assert result.n == 1 and result.details["percentile_ranks"]["0"] == pytest.approx(20 / 25)


def test_a4_next_buy_after_a_loss_as_a_share_of_holdings(fake_store):
    trades = make_trades(
        [
            ("b1", utc(2026, 1, 10, 10), "buy", "BTC", 1, 100.0),
            ("s_loss", utc(2026, 1, 20, 10), "sell", "BTC", 0.5, 50.0),  # below cost: a loss
            ("b2", utc(2026, 1, 22, 10), "buy", "ETH", 1, 10.0),  # total_value 10, within 7 days
            ("s_gain", utc(2026, 2, 1, 10), "sell", "BTC", 0.25, 500.0),  # a gain
            ("b3", utc(2026, 2, 15, 10), "buy", "ETH", 1, 10.0),  # 14 days later: not within the window
        ]
    )
    markets = markets_for("BTC", "ETH")
    ensure(fake_store, markets, utc(2026, 1, 1), utc(2026, 3, 1))
    result = add_after_loss_indicator(trades, fake_store, markets)
    holdings_at_b2 = 0.5 * fake_close(utc(2026, 1, 22, 10))
    assert result.details["ratios_after_loss"] == [pytest.approx(10.0 / holdings_at_b2)]
    assert result.details["ratios_after_gain"] == []
    assert result.value == {"after_loss": None, "after_gain": None}  # both sides under 5
    assert "1 sells with no decision buy within 7 days" in result.note
    assert result.n == 1


def test_a4_a_buy_counts_once_and_goes_to_the_last_sale_before_it(fake_store):
    trades = make_trades(
        [
            ("b1", utc(2026, 1, 10, 10), "buy", "BTC", 2, 100.0),
            ("s_loss", utc(2026, 1, 20, 10), "sell", "BTC", 0.5, 50.0),
            ("s_gain", utc(2026, 1, 21, 10), "sell", "BTC", 0.5, 500.0),
            ("b2", utc(2026, 1, 22, 10), "buy", "ETH", 1, 10.0),
        ]
    )
    markets = markets_for("BTC", "ETH")
    ensure(fake_store, markets, utc(2026, 1, 1), utc(2026, 3, 1))
    result = add_after_loss_indicator(trades, fake_store, markets)
    assert result.details["n_after_loss"] == 0 and result.details["n_after_gain"] == 1


def test_a5_rank_effect_needs_three_positions(fake_store):
    trades = make_trades(
        [
            ("b_btc", utc(2026, 1, 5, 10), "buy", "BTC", 1, 100.0),
            ("b_eth", utc(2026, 1, 6, 10), "buy", "ETH", 1, 50.0),  # cheaper cost: the best return
            ("b_sol", utc(2026, 1, 7, 10), "buy", "SOL", 1, 99_999.0),  # far above market: the worst
            ("s_btc", utc(2026, 1, 20, 10), "sell", "BTC", 0.5, 5000.0),  # middle of the three: not extreme
            ("s_sol", utc(2026, 1, 21, 10), "sell", "SOL", 0.5, 1.0),  # the worst: extreme
            ("s_eth_late", utc(2026, 1, 25, 10), "sell", "ETH", 1, 5000.0),  # still 3 held: best: extreme
        ]
    )
    markets = markets_for("BTC", "ETH", "SOL")
    ensure(fake_store, markets, utc(2026, 1, 1), utc(2026, 2, 1))
    result = rank_effect_indicator(trades, fake_store, markets)
    assert result.n == 3 and result.details["extreme"] == 2
    assert result.value["share_extreme"] == pytest.approx(2 / 3)
    assert result.value["baseline"] == pytest.approx(2 / 3)
    assert "small sample" in result.note
    # with only two positions held, a sell is skipped and counted
    two = make_trades(
        [
            ("b_btc", utc(2026, 1, 5, 10), "buy", "BTC", 1, 100.0),
            ("b_eth", utc(2026, 1, 6, 10), "buy", "ETH", 1, 50.0),
            ("s_btc", utc(2026, 1, 20, 10), "sell", "BTC", 1, 5000.0),
        ]
    )
    skipped = rank_effect_indicator(two, fake_store, markets)
    assert skipped.n == 0 and "1 sells skipped with fewer than 3 positions" in skipped.note


def test_a6_repurchase_two_definitions(fake_store):
    trades = make_trades(
        [
            ("b_btc", utc(2026, 1, 5, 10), "buy", "BTC", 1, 100.0),
            ("b_eth", utc(2026, 1, 6, 10), "buy", "ETH", 1, 100.0),
            ("b_sol", utc(2026, 1, 7, 10), "buy", "SOL", 1, 100.0),
            ("s_btc", utc(2026, 2, 1, 10), "sell", "BTC", 1, 5000.0),  # gain, liquidation
            ("s_eth", utc(2026, 2, 1, 11), "sell", "ETH", 0.5, 50.0),  # loss, partial
            ("b_btc2", utc(2026, 3, 1, 10), "buy", "BTC", 1, 100.0),  # bought back within 90 days
            ("s_sol", utc(2026, 11, 1, 10), "sell", "SOL", 1, 5000.0),  # not 90 days old at `now`
        ]
    )
    result = repurchase_indicator(trades, now=utc(2026, 12, 1))
    assert result.value["any_sale"] == {"after_gain": 1.0, "after_loss": 0.0}
    assert result.value["liquidation"] == {"after_gain": 1.0, "after_loss": None}
    assert result.details["any_sale"] == {"n_gain": 1, "n_loss": 1}
    assert result.details["liquidation"] == {"n_gain": 1, "n_loss": 0}
    assert "1 sells not yet 90 days old" in result.note and "small sample" in result.note
    assert result.n == 2


def test_a1_ignores_non_decision_sales(fake_store):
    trades = make_trades(
        [
            ("b1", utc(2026, 1, 5, 10), "buy", "BTC", 1, 100.0),
            ("b2", utc(2026, 1, 6, 10), "buy", "ETH", 1, 100.0),
            ("s1", utc(2026, 1, 20, 10), "sell", "BTC", 1, 5000.0),
        ]
    )
    markets = markets_for("BTC", "ETH")
    ensure(fake_store, markets, utc(2026, 1, 1), utc(2026, 2, 1))
    assert disposition_indicator(trades, fake_store, markets).n == 1
    trades["non_decision"] = [False, False, True]
    result = disposition_indicator(trades, fake_store, markets)
    assert result.n == 0 and result.value is None and result.note == "small sample"


def test_all_six_run_on_the_sample_and_compare_equal_to_themselves(sample_backup, sample_trades, fake_store):
    markets = ensure_candles(sample_backup, sample_trades, fake_store)
    scored = score_trades(sample_trades, fake_store, markets, now=utc(2026, 9, 19))
    indicators = compute_checkup(scored, fake_store, markets, now=utc(2026, 9, 19))
    assert set(indicators) == {"A1", "A2", "A3", "A4", "A5", "A6"}
    numbers = flatten_numbers(indicators)
    assert numbers["A1.n"] > 0 and numbers["A3.n"] > 0
    worst, bad = compare_checkups(indicators, indicators)
    assert worst == 0.0 and bad == []
    # scaling every price by the same factor changes nothing (that is the point of the demo ledger) ...
    scaled = compute_checkup(scored.assign(price=scored["price"] * 1.5), fake_store, markets, now=utc(2026, 9, 19))
    assert compare_checkups(indicators, scaled)[1] == []
    # ... but doubling totalValue alone moves A2 and A4
    shifted = compute_checkup(scored.assign(total_value=scored["total_value"] * 2), fake_store, markets, now=utc(2026, 9, 19))
    worst, bad = compare_checkups(indicators, shifted)
    assert bad and worst > 1e-6 and all(key.startswith(("A2", "A4")) for key in bad)
