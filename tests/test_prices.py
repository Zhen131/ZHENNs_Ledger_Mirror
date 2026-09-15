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
