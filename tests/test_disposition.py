from ledger_mirror.disposition import compute_disposition
from tests.conftest import make_trades, utc


def test_odean_counts_on_a_hand_built_ledger(fake_store):
    # Fake close rises 1 per hour, so every earlier purchase is a paper gain
    # at any later moment, and a sell always realizes a gain.
    trades = make_trades(
        [
            ("b1", utc(2026, 1, 5, 10), "buy", "BTC", 1, 100.0),
            ("b2", utc(2026, 1, 6, 10), "buy", "ETH", 1, 100.0),
            ("b3", utc(2026, 1, 7, 10), "buy", "SOL", 1, 99_999.0),  # bought far above market: a loser
            ("s1", utc(2026, 1, 20, 10), "sell", "BTC", 1, 5000.0),  # sold above cost: realized gain
        ]
    )
    markets = {a: ("binance", f"{a}USDT") for a in ("BTC", "ETH", "SOL")}
    for _, symbol in markets.values():
        fake_store.ensure("binance", symbol, utc(2026, 1, 1), utc(2026, 2, 1))
    result = compute_disposition(trades, fake_store, markets)
    assert result.sale_days == 1
    assert result.realized_gains == 1
    assert result.paper_gains == 1  # ETH
    assert result.paper_losses == 1  # SOL
    assert result.realized_losses == 0
    assert result.pgr == 0.5
    assert result.plr == 0.0
    assert result.disposition_effect == 0.5


def test_no_sales_means_not_computable(fake_store):
    trades = make_trades([("b1", utc(2026, 1, 5, 10), "buy", "BTC", 1, 100.0)])
    fake_store.ensure("binance", "BTCUSDT", utc(2026, 1, 1), utc(2026, 2, 1))
    result = compute_disposition(trades, fake_store, {"BTC": ("binance", "BTCUSDT")})
    assert result.sale_days == 0
    assert result.disposition_effect is None
