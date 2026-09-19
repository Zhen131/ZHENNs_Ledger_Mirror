from datetime import timedelta

from tests.conftest import utc


def test_ensure_fetches_once_and_caches_to_csv(fake_store):
    start, end = utc(2026, 1, 1), utc(2026, 1, 3)
    fake_store.ensure("binance", "BTCUSDT", start, end)
    assert fake_store.fetcher.calls == 1
    assert fake_store.path("binance", "BTCUSDT").exists()
    fake_store.ensure("binance", "BTCUSDT", start, end)
    assert fake_store.fetcher.calls == 1  # covered, no refetch


def test_ensure_extends_when_range_grows(fake_store):
    fake_store.ensure("binance", "BTCUSDT", utc(2026, 1, 1), utc(2026, 1, 2))
    fake_store.ensure("binance", "BTCUSDT", utc(2026, 1, 1), utc(2026, 1, 5))
    assert fake_store.fetcher.calls == 2
    assert fake_store.latest_open("binance", "BTCUSDT") >= utc(2026, 1, 4, 23)


def test_close_at_uses_the_candle_containing_the_moment(fake_store):
    fake_store.ensure("binance", "BTCUSDT", utc(2026, 1, 1), utc(2026, 1, 2))
    on_the_hour = fake_store.close_at("binance", "BTCUSDT", utc(2026, 1, 1, 5, 0))
    mid_hour = fake_store.close_at("binance", "BTCUSDT", utc(2026, 1, 1, 5, 37))
    next_hour = fake_store.close_at("binance", "BTCUSDT", utc(2026, 1, 1, 6, 0))
    assert on_the_hour == mid_hour
    assert next_hour == on_the_hour + 1
    assert fake_store.close_at("binance", "BTCUSDT", utc(2026, 1, 1) - timedelta(days=30)) is None


def test_offline_store_never_fetches_and_records_the_gap(tmp_path):
    from ledger_mirror.prices import CandleStore
    from tests.conftest import CountingFetcher, linear_candles

    fetcher = CountingFetcher(linear_candles)
    online = CandleStore(tmp_path, fetchers={"binance": fetcher, "okx": fetcher})
    online.ensure("binance", "BTCUSDT", utc(2026, 1, 1), utc(2026, 1, 3))
    assert fetcher.calls == 1

    def refuse(symbol, start, end):
        raise AssertionError("offline store must not fetch")

    offline = CandleStore(tmp_path, fetchers={"binance": refuse, "okx": refuse}, offline=True)
    frame = offline.ensure("binance", "BTCUSDT", utc(2026, 1, 1), utc(2026, 1, 10))
    assert len(frame) == len(online.load("binance", "BTCUSDT"))
    assert offline.gaps and offline.gaps[0][1] == "BTCUSDT" and offline.gaps[0][3] is not None
    assert "not due" in offline.offline_note() and "BTCUSDT" in offline.offline_note()
    assert offline.ensure("binance", "ETHUSDT", utc(2026, 1, 1), utc(2026, 1, 2)).empty
    assert offline.close_at("binance", "ETHUSDT", utc(2026, 1, 1, 5)) is None
    assert offline.close_at("binance", "BTCUSDT", utc(2026, 1, 1, 5)) == online.close_at("binance", "BTCUSDT", utc(2026, 1, 1, 5))
    assert "every candle range is covered" in CandleStore(tmp_path, offline=True).offline_note()


def test_offline_uses_the_cached_provider_and_scores_only_what_is_cached(tmp_path):
    import json

    from ledger_mirror.backup import parse_backup, trades_frame
    from ledger_mirror.outcomes import ensure_candles, score_trades
    from ledger_mirror.prices import CandleStore
    from tests.conftest import SAMPLE, linear_candles

    raw = json.loads(SAMPLE.read_text(encoding="utf-8"))
    backup = parse_backup(raw)
    trades = trades_frame(backup)
    trades = trades[trades["asset_symbol"] == "BTC"]
    # an earlier online run cached BTC under OKX only, and only up to mid 2026
    online = CandleStore(tmp_path, fetchers={"binance": linear_candles, "okx": linear_candles})
    online.ensure("okx", "BTC-USDT", utc(2024, 12, 1), utc(2026, 6, 1))

    def refuse(symbol, start, end):
        raise AssertionError("offline store must not fetch")

    offline = CandleStore(tmp_path, fetchers={"binance": refuse, "okx": refuse}, offline=True)
    markets = ensure_candles(backup, trades, offline)
    assert markets["BTC"] == ("okx", "BTC-USDT")
    scored = score_trades(trades, offline, markets, horizons=(7,), now=utc(2026, 9, 19))
    late = scored[scored["occurred_at"] >= "2026-06"]
    assert len(late) and not late["due_7d"].any()  # past the cache: not due, no crash
    early = scored[scored["occurred_at"] < "2026-05"]
    assert early["due_7d"].all()
