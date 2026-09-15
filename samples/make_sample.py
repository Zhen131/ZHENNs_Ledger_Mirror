"""Generate the fictional sample backup used by every test and demo run.

The people, amounts and notes are invented. Trade prices are taken from
public daily closes (with a little noise) so that outcome scores on the sample
look like real numbers, but nothing in this file comes from a real ledger.

Run once, then commit the JSON:

    .venv/bin/python samples/make_sample.py
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import requests

OUT = Path(__file__).with_name("sample_backup.json")
SEED = 20260915
ASSETS = ["BTC", "ETH", "SOL", "DOGE"]
NAMES = {"BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana", "DOGE": "Dogecoin"}
QUANTITY = {"BTC": ("0.01", "0.03"), "ETH": ("0.2", "0.6"), "SOL": ("2", "6"), "DOGE": ("400", "1500")}

# (date, asset, type, time or None, zone, rawText or None, note or None)
# Notes are in the trader's own words: Chinese, English, or mixed. Roughly
# 40% of trades are silent on purpose.
SCRIPT = [
    ("2025-01-12", "BTC", "buy", "21:40:00", "Asia/Shanghai", "按计划定投，不看价格。", None),
    ("2025-01-20", "SOL", "buy", "23:05:00", "Asia/Shanghai", "涨疯了，忍不住追了一点，怕错过。", None),
    ("2025-02-03", "ETH", "buy", "10:15:00", "Asia/Shanghai", None, "定投"),
    ("2025-02-03", "BTC", "buy", None, "Asia/Shanghai", None, None),
    ("2025-02-25", "SOL", "sell", "08:50:00", "Asia/Shanghai", "跌得太狠了，先跑，受不了了。", None),
    ("2025-03-04", "ETH", "sell", "19:30:00", "Asia/Shanghai", "要交房租了，不想卖但没办法，先卖一部分。", None),
    ("2025-03-11", "BTC", "buy", "22:10:00", "Asia/Shanghai", "基本面没变，长期看好，跌了正好加仓。", None),
    ("2025-03-18", "DOGE", "buy", "01:20:00", "Asia/Shanghai", "无聊，随便买点。", None),
    ("2025-04-07", "BTC", "buy", None, "Asia/Shanghai", None, "定投"),
    ("2025-04-09", "SOL", "buy", "23:55:00", "Asia/Shanghai", "上次卖飞了，这次一定要拿回来。", None),
    ("2025-04-22", "ETH", "buy", "20:00:00", "Asia/Shanghai", "不知道为什么涨，先买一点试试。", None),
    ("2025-05-05", "DOGE", "sell", "14:45:00", "Asia/Shanghai", None, None),
    ("2025-05-12", "BTC", "buy", "09:30:00", "Asia/Shanghai", "按计划定投。", None),
    ("2025-05-22", "ETH", "sell", "21:15:00", "Asia/Shanghai", "到了目标价，按计划止盈一半。", None),
    ("2025-06-02", "SOL", "buy", "22:40:00", "Asia/Shanghai", "涨了不少但感觉还能涨，再加一点。", None),
    ("2025-06-16", "BTC", "buy", None, "Asia/Shanghai", None, None),
    ("2025-06-23", "ETH", "buy", "11:05:00", "Asia/Shanghai", "早知道不卖了，重新买回来。", None),
    ("2025-07-07", "DOGE", "buy", "23:30:00", "Asia/Shanghai", "群里都在喊，跟着买了一点。", None),
    ("2025-07-14", "BTC", "buy", "08:00:00", "Asia/Shanghai", "定投。", None),
    ("2025-07-28", "SOL", "sell", "16:20:00", "Asia/Shanghai", "本来想全卖，忍住了，只卖了一点。", None),
    ("2025-08-11", "ETH", "buy", "10:30:00", "Asia/Shanghai", None, None),
    ("2025-08-25", "BTC", "sell", "22:00:00", "Asia/Shanghai", "要交学费，卖一点换现金。", None),
    ("2025-09-08", "BTC", "buy", "09:10:00", "Europe/Budapest", "Breakout above the range, buying the retest.", None),
    ("2025-09-15", "SOL", "buy", "18:40:00", "Europe/Budapest", "ETF 消息出来了，long-term bullish，加仓。", None),
    ("2025-09-29", "DOGE", "sell", "12:00:00", "Europe/Budapest", "应该还会跌，先出。", None),
    ("2025-10-06", "ETH", "buy", None, "Europe/Budapest", None, "定投"),
    ("2025-10-13", "BTC", "buy", "07:45:00", "Europe/Budapest", "按计划定投，不看价格。", None),
    ("2025-10-27", "SOL", "buy", "23:20:00", "Europe/Budapest", "又涨了，怕错过，追一点。", None),
    ("2025-11-03", "BTC", "sell", "15:30:00", "Europe/Budapest", "跌穿了，慌了，先卖一半。", None),
    ("2025-11-17", "ETH", "buy", "20:10:00", "Europe/Budapest", None, None),
    ("2025-11-24", "DOGE", "buy", "02:15:00", "Europe/Budapest", "睡不着，随手买了点。", None),
    ("2025-12-08", "BTC", "buy", "08:30:00", "Europe/Budapest", "定投。", None),
    ("2025-12-22", "SOL", "sell", "10:00:00", "Europe/Budapest", "到目标价了，按计划止盈。", None),
    ("2026-01-05", "ETH", "buy", None, "Europe/Budapest", None, None),
    ("2026-01-19", "BTC", "buy", "09:00:00", "Europe/Budapest", "按计划定投。", None),
    ("2026-02-02", "DOGE", "sell", "13:20:00", "Europe/Budapest", None, None),
    ("2026-02-16", "SOL", "buy", "22:50:00", "Europe/Budapest", "这次不一样，链上数据很强，重仓。", None),
    ("2026-03-02", "BTC", "buy", "08:15:00", "Europe/Budapest", "定投。", None),
    ("2026-03-16", "ETH", "sell", "17:40:00", "Europe/Budapest", "受不了了，跌成这样，清了。", None),
    ("2026-04-06", "BTC", "buy", None, "Europe/Budapest", None, "定投"),
    ("2026-04-20", "SOL", "buy", "21:30:00", "Europe/Budapest", "反弹了，应该见底了吧，补一点。", None),
    ("2026-05-04", "DOGE", "buy", "23:45:00", "Europe/Budapest", "看到推特上又在炒，买一点玩玩。", None),
    ("2026-05-18", "BTC", "buy", "08:40:00", "Europe/Budapest", "按计划定投，不看价格。", None),
    ("2026-06-01", "ETH", "buy", "19:00:00", "Europe/Budapest", "跌了很多，长期看好，慢慢建仓。", None),
    ("2026-06-15", "SOL", "sell", "11:10:00", "Europe/Budapest", "要交房租，卖一点。", None),
    ("2026-07-06", "BTC", "buy", "09:05:00", "Europe/Budapest", None, None),
    ("2026-07-20", "DOGE", "sell", "14:00:00", "Europe/Budapest", "涨了一倍，够了，跑。", None),
    ("2026-08-03", "ETH", "buy", "20:30:00", "Europe/Budapest", "定投。", None),
    ("2026-08-24", "SOL", "buy", "23:10:00", "Europe/Budapest", "又开始涨了，不想错过这波。", None),
    ("2026-09-07", "BTC", "buy", "08:20:00", "Europe/Budapest", "按计划定投。", None),
    ("2026-09-10", "ETH", "buy", "21:00:00", "Europe/Budapest", "市场莫名其妙地涨，看不懂，先小买一点。", None),
]


def daily_closes(symbol: str, start: str, end: str) -> dict[str, float]:
    start_ms = int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp() * 1000)
    end_ms = int((datetime.fromisoformat(end).replace(tzinfo=timezone.utc) + timedelta(days=1)).timestamp() * 1000)
    response = requests.get(
        "https://api.binance.com/api/v3/klines",
        params={"symbol": f"{symbol}USDT", "interval": "1d", "startTime": start_ms, "endTime": end_ms, "limit": 1000},
        timeout=30,
    )
    response.raise_for_status()
    return {
        datetime.fromtimestamp(int(item[0]) / 1000, tz=timezone.utc).strftime("%Y-%m-%d"): float(item[4])
        for item in response.json()
    }


def quantize(value: Decimal, places: int) -> str:
    return str(value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP).normalize())


def main() -> None:
    random.seed(SEED)
    closes = {asset: daily_closes(asset, SCRIPT[0][0], SCRIPT[-1][0]) for asset in ASSETS}
    trades = []
    for index, (day, asset, trade_type, clock, zone, raw_text, note) in enumerate(SCRIPT, start=1):
        close = closes[asset][day]
        price = Decimal(str(round(close * (1 + random.uniform(-0.015, 0.015)), 4 if close > 1 else 6)))
        low, high = QUANTITY[asset]
        quantity = Decimal(str(round(random.uniform(float(low), float(high)), 3 if asset != "DOGE" else 0)))
        total_value = quantity * price
        fee = total_value * Decimal("0.001")
        if clock:
            offset = "+08:00" if zone == "Asia/Shanghai" else ("+02:00" if day[5:7] in {"04", "05", "06", "07", "08", "09", "10"} else "+01:00")
            occurred_at = f"{day}T{clock}{offset}"
            precision = "second"
        else:
            occurred_at = day
            precision = "day"
        trade = {
            "id": f"trade-sample-{index:03d}",
            "occurredAt": occurred_at,
            "occurredTimeZone": zone,
            "timePrecision": precision,
            "type": trade_type,
            "assetSymbol": asset,
            "quantity": str(quantity.normalize()),
            "price": str(price.normalize()),
            "totalValue": quantize(total_value, 8),
            "currency": "USDT",
            "fee": quantize(fee, 8),
            "feeCurrency": "USDT",
            "platform": "Sample Exchange",
        }
        if note:
            trade["note"] = note
        if raw_text:
            trade["rawText"] = raw_text
        created = occurred_at if "T" in occurred_at else f"{day}T12:00:00Z"
        trade["createdAt"] = created
        trade["updatedAt"] = created
        trades.append(trade)

    envelope = {
        "backupFormatVersion": 3,
        "appVersion": "0.1.0-sample",
        "exportedAt": "2026-09-15T22:00:00.000Z",
        "ledgerSchemaVersion": 5,
        "ledgerData": {
            "schemaVersion": 5,
            "assets": [
                {
                    "id": f"asset-sample-{asset.lower()}",
                    "symbol": asset,
                    "name": NAMES[asset],
                    "quoteCurrency": "USDT",
                    "binanceMapping": {"provider": "binance", "symbol": f"{asset}USDT", "baseAsset": asset, "quoteAsset": "USDT"},
                    "createdAt": "2025-01-01T00:00:00Z",
                    "updatedAt": "2025-01-01T00:00:00Z",
                }
                for asset in ASSETS
            ],
            "trades": trades,
            "cashEvents": [
                {
                    "id": "cash-sample-001",
                    "occurredAt": "2025-01-10",
                    "timePrecision": "day",
                    "type": "deposit",
                    "currency": "USDT",
                    "amount": "5000",
                    "note": "Fictional opening deposit.",
                    "createdAt": "2025-01-10T12:00:00Z",
                    "updatedAt": "2025-01-10T12:00:00Z",
                }
            ],
            "assetTransfers": [],
            "priceSnapshots": [],
            "feeRules": [],
        },
    }
    OUT.write_text(json.dumps(envelope, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT} with {len(trades)} trades")


if __name__ == "__main__":
    main()
