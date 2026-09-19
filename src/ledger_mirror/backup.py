"""Read the plaintext backup exported by ZHENNs_Ledger.

The backup is a JSON envelope (backup format 3, ledger schema 5) with exactly
five top-level keys. This module only reads it; it never writes a backup and
never touches the encrypted ledger file.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

import pandas as pd

from .words import human_text

BACKUP_FORMAT_VERSION = 3
LEDGER_SCHEMA_VERSION = 5
ENVELOPE_KEYS = (
    "backupFormatVersion",
    "appVersion",
    "exportedAt",
    "ledgerSchemaVersion",
    "ledgerData",
)

TimePrecision = Literal["day", "minute", "second"]


class BackupFormatError(ValueError):
    """The file is not a backup this program understands."""


@dataclass(frozen=True)
class Trade:
    """One executed trade, as stored in the ledger."""

    id: str
    occurred_at: str
    occurred_time_zone: str | None
    time_precision: TimePrecision
    type: Literal["buy", "sell"]
    asset_symbol: str
    quantity: Decimal
    price: Decimal
    total_value: Decimal
    fee: Decimal
    fee_currency: str
    platform: str | None
    note: str | None
    raw_text: str | None

    @property
    def occurred_utc(self) -> datetime:
        """The moment of the trade in UTC.

        Trades recorded only to the day carry no clock time; they are placed at
        12:00 local time (the recorded zone, else UTC) so that a "day after"
        lookup lands inside the following day rather than on its boundary.
        """
        return trade_moment_utc(
            self.occurred_at, self.occurred_time_zone, self.time_precision
        )

    @property
    def has_raw_text(self) -> bool:
        return bool(self.raw_text and self.raw_text.strip())

    @property
    def has_note(self) -> bool:
        return bool(self.note and self.note.strip())

    @property
    def words(self) -> str | None:
        """The trader's own words, if either column holds any (see ``words.py``)."""
        return human_text(self)

    @property
    def has_words(self) -> bool:
        return self.words is not None


@dataclass(frozen=True)
class Backup:
    app_version: str
    exported_at: str
    assets: list[dict[str, Any]]
    trades: list[Trade]
    price_snapshots: list[dict[str, Any]]
    cash_events: list[dict[str, Any]]
    asset_transfers: list[dict[str, Any]]

    def binance_symbol(self, asset_symbol: str) -> str | None:
        """The Binance market symbol the ledger mapped this asset to, if any."""
        for asset in self.assets:
            if asset.get("symbol") == asset_symbol:
                mapping = asset.get("binanceMapping")
                if isinstance(mapping, dict) and mapping.get("symbol"):
                    return str(mapping["symbol"])
                return None
        return None


def trade_moment_utc(
    occurred_at: str, occurred_time_zone: str | None, time_precision: str
) -> datetime:
    if time_precision == "day" or "T" not in occurred_at:
        day = datetime.strptime(occurred_at[:10], "%Y-%m-%d")
        zone = ZoneInfo(occurred_time_zone) if occurred_time_zone else timezone.utc
        local_noon = day.replace(hour=12, tzinfo=zone)
        return local_noon.astimezone(timezone.utc)
    moment = datetime.fromisoformat(occurred_at.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        zone = ZoneInfo(occurred_time_zone) if occurred_time_zone else timezone.utc
        moment = moment.replace(tzinfo=zone)
    return moment.astimezone(timezone.utc)


def load_backup(path: str | Path) -> Backup:
    """Parse a backup file. Raises BackupFormatError on anything unexpected."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return parse_backup(raw)


def parse_backup(raw: Any) -> Backup:
    if not isinstance(raw, dict):
        raise BackupFormatError("backup must be a JSON object")
    if tuple(raw.keys()) != ENVELOPE_KEYS:
        raise BackupFormatError(
            f"backup must have exactly these top-level keys in order: {ENVELOPE_KEYS}"
        )
    if raw["backupFormatVersion"] != BACKUP_FORMAT_VERSION:
        raise BackupFormatError(
            f"unsupported backupFormatVersion {raw['backupFormatVersion']!r}; expected {BACKUP_FORMAT_VERSION}"
        )
    if raw["ledgerSchemaVersion"] != LEDGER_SCHEMA_VERSION:
        raise BackupFormatError(
            f"unsupported ledgerSchemaVersion {raw['ledgerSchemaVersion']!r}; expected {LEDGER_SCHEMA_VERSION}"
        )
    data = raw["ledgerData"]
    if not isinstance(data, dict) or data.get("schemaVersion") != LEDGER_SCHEMA_VERSION:
        raise BackupFormatError("ledgerData.schemaVersion must be 5")

    trades = [_parse_trade(item) for item in data.get("trades", [])]
    ids = [trade.id for trade in trades]
    if len(ids) != len(set(ids)):
        raise BackupFormatError("trade ids are not unique")

    return Backup(
        app_version=str(raw["appVersion"]),
        exported_at=str(raw["exportedAt"]),
        assets=list(data.get("assets", [])),
        trades=trades,
        price_snapshots=list(data.get("priceSnapshots", [])),
        cash_events=list(data.get("cashEvents", [])),
        asset_transfers=list(data.get("assetTransfers", [])),
    )


def _parse_trade(item: dict[str, Any]) -> Trade:
    try:
        return Trade(
            id=str(item["id"]),
            occurred_at=str(item["occurredAt"]),
            occurred_time_zone=item.get("occurredTimeZone"),
            time_precision=item["timePrecision"],
            type=item["type"],
            asset_symbol=str(item["assetSymbol"]),
            quantity=Decimal(item["quantity"]),
            price=Decimal(item["price"]),
            total_value=Decimal(item["totalValue"]),
            fee=Decimal(item.get("fee", "0")),
            fee_currency=str(item.get("feeCurrency", "USDT")),
            platform=item.get("platform"),
            note=item.get("note"),
            raw_text=item.get("rawText"),
        )
    except KeyError as missing:
        raise BackupFormatError(f"trade {item.get('id')!r} lacks {missing}") from None


def trades_frame(backup: Backup) -> pd.DataFrame:
    """The trades as a DataFrame, one row per trade, sorted by moment."""
    rows = [
        {
            "trade_id": trade.id,
            "occurred_at": trade.occurred_at,
            "occurred_time_zone": trade.occurred_time_zone,
            "time_precision": trade.time_precision,
            "moment_utc": trade.occurred_utc,
            "type": trade.type,
            "asset_symbol": trade.asset_symbol,
            "quantity": float(trade.quantity),
            "price": float(trade.price),
            "total_value": float(trade.total_value),
            "fee": float(trade.fee),
            "fee_currency": trade.fee_currency,
            "platform": trade.platform,
            "has_raw_text": trade.has_raw_text,
            "has_note": trade.has_note,
            "raw_text": trade.raw_text,
            "note": trade.note,
            "words": trade.words,
            "has_words": trade.has_words,
        }
        for trade in backup.trades
    ]
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    return frame.sort_values("moment_utc", kind="stable").reset_index(drop=True)
