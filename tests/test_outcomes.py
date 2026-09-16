import math

from ledger_mirror.outcomes import outcome_summary, score_trades
from tests.conftest import make_trades, utc


def _markets():
    return {"BTC": ("binance", "BTCUSDT")}


def test_buy_scores_positive_when_price_rises(fake_store):
    trades = make_trades([("t1", utc(2026, 1, 10, 12, 30), "buy", "BTC", 1, 1000.0)])
    fake_store.ensure("binance", "BTCUSDT", utc(2026, 1, 1), utc(2026, 6, 1))
    scored = score_trades(trades, fake_store, _markets(), horizons=(1, 7), now=utc(2026, 6, 1))
    at_trade = scored.loc[0, "price_at_trade"]
    # the fake close rises by exactly 1 per hour, so +1 day == +24
    assert scored.loc[0, "score_1d"] == (at_trade + 24 - 1000.0) / 1000.0
    assert scored.loc[0, "score_7d"] > scored.loc[0, "score_1d"] > 0
    assert scored.loc[0, "market_1d"] == 24 / at_trade


def test_sell_flips_the_sign(fake_store):
    trades = make_trades([("t1", utc(2026, 1, 10, 12, 30), "sell", "BTC", 1, 1000.0)])
    fake_store.ensure("binance", "BTCUSDT", utc(2026, 1, 1), utc(2026, 6, 1))
    scored = score_trades(trades, fake_store, _markets(), horizons=(1,), now=utc(2026, 6, 1))
    assert scored.loc[0, "score_1d"] < 0  # price rose after a sell: the sell was wrong


def test_horizons_not_yet_elapsed_stay_empty(fake_store):
    trades = make_trades([("t1", utc(2026, 5, 30, 12, 0), "buy", "BTC", 1, 1000.0)])
    fake_store.ensure("binance", "BTCUSDT", utc(2026, 1, 1), utc(2026, 6, 1))
    scored = score_trades(trades, fake_store, _markets(), horizons=(1, 7), now=utc(2026, 6, 1))
    assert not math.isnan(scored.loc[0, "score_1d"])
    assert math.isnan(scored.loc[0, "score_7d"])
    assert bool(scored.loc[0, "due_7d"]) is False


def test_summary_counts_due_rows(fake_store):
    trades = make_trades(
        [
            ("t1", utc(2026, 1, 10), "buy", "BTC", 1, 1000.0),
            ("t2", utc(2026, 5, 30), "buy", "BTC", 1, 1000.0),
        ]
    )
    fake_store.ensure("binance", "BTCUSDT", utc(2026, 1, 1), utc(2026, 6, 1))
    scored = score_trades(trades, fake_store, _markets(), horizons=(7,), now=utc(2026, 6, 1))
    summary = outcome_summary(scored, horizons=(7,))
    buy_row = summary[summary["type"] == "buy"].iloc[0]
    assert buy_row["trades"] == 2 and buy_row["due"] == 1


def test_binance_rejection_falls_back_to_okx(tmp_path):
    from ledger_mirror.backup import parse_backup
    from ledger_mirror.outcomes import ensure_candles
    from ledger_mirror.prices import CandleFetchError, CandleStore
    from tests.conftest import linear_candles
    import json
    from tests.conftest import SAMPLE

    raw = json.loads(SAMPLE.read_text(encoding="utf-8"))
    raw["ledgerData"]["assets"][0]["binanceMapping"] = None  # BTC without a mapping
    backup = parse_backup(raw)
    from ledger_mirror.backup import trades_frame

    trades = trades_frame(backup)
    trades = trades[trades["asset_symbol"] == "BTC"]

    def binance_says_no(symbol, start, end):
        raise CandleFetchError("Invalid symbol.")

    store = CandleStore(tmp_path, fetchers={"binance": binance_says_no, "okx": linear_candles})
    markets = ensure_candles(backup, trades, store)
    assert markets["BTC"] == ("okx", "BTC-USDT")
    assert store.path("okx", "BTC-USDT").exists()
