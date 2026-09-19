"""The demo ledger: real trades × one constant, plus the trader's own words.

Every quantity, fee, total value and transfer quantity is multiplied by the
same constant ``k``; prices, times, time zones, precisions, currencies,
platforms and assets are untouched. Because every behavioural indicator is
a ratio of such quantities or uses prices only, the demo ledger behaves
exactly like the real one — that is checked, not assumed (``checkup`` on
both must agree). The real cash history is dropped and replaced by one
opening deposit; ``k`` must keep the simulated cash balance non-negative at
every moment. ``k`` is never written anywhere by this module.

The file is edited as plain JSON (``json.load`` → change keys → ``json.dump``)
so that every key the ledger's importer requires survives untouched. All
arithmetic is ``decimal.Decimal``; nothing is ever formatted with
``str(Decimal)`` (that can produce scientific notation the ledger rejects).

Privacy: ``rawText`` is removed from every trade and ``note`` from every
trade without a sentence in ``notes_sources.json`` (the history tool's
template sentences quote real quantities); every transfer and
price-snapshot ``note`` is removed as well (free text that may name a
quantity in any script). Optional ``quantitySortKey`` / ``totalValueSortKey``
are scaled like the values they mirror.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import ROUND_DOWN, ROUND_HALF_UP, ROUND_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from zoneinfo import ZoneInfo

DECIMAL_PATTERN = re.compile(r"^-?(?:0|[1-9]\d*)(?:\.\d+)?$")
MAX_PLACES = 18
TOTAL_VALUE_PLACES = 8
TOTAL_VALUE_TOLERANCE = Decimal("0.01")
K_MAX_PLACES = 6


class DemoLedgerError(ValueError):
    """The demo ledger cannot be generated as asked; the message says why."""


@dataclass
class DemoReport:
    trades: int = 0
    transfers: int = 0
    price_snapshots: int = 0
    notes_written: int = 0
    notes_by_source: dict[str, int] = field(default_factory=dict)
    total_value_recomputed: int = 0
    total_value_rounded_to_8_places: int = 0
    values_cut_to_18_places: int = 0
    transfer_notes_dropped: int = 0
    snapshot_notes_dropped: int = 0
    deposit_date: str = ""
    cash_never_below_zero: bool = True

    def summary(self) -> str:
        sources = ", ".join(f"{k} {v}" for k, v in sorted(self.notes_by_source.items())) or "none"
        return "\n".join(
            [
                f"trades {self.trades}, transfers {self.transfers}, price snapshots {self.price_snapshots}",
                f"opening deposit dated {self.deposit_date}; cash stayed >= 0 throughout: {self.cash_never_below_zero}",
                f"notes written into trades: {self.notes_written} ({sources}); rawText removed from every trade",
                f"totalValue recomputed as quantity × price: {self.total_value_recomputed}; rounded to {TOTAL_VALUE_PLACES} places: {self.total_value_rounded_to_8_places}",
                f"values cut or rounded to {MAX_PLACES} decimal places: {self.values_cut_to_18_places}",
                f"notes dropped: transfers {self.transfer_notes_dropped}, price snapshots {self.snapshot_notes_dropped}",
            ]
        )


def parse_k(text: str) -> Decimal:
    """A positive decimal string with at most 6 decimal places."""
    if not isinstance(text, str) or not DECIMAL_PATTERN.match(text):
        raise DemoLedgerError("k must be a plain decimal string such as 0.25 (no exponent, no sign)")
    places = len(text.split(".")[1]) if "." in text else 0
    if places > K_MAX_PLACES:
        raise DemoLedgerError(f"k must have at most {K_MAX_PLACES} decimal places")
    value = Decimal(text)
    if value <= 0:
        raise DemoLedgerError("k must be greater than 0")
    return value


def decimal_str(value: Decimal) -> str:
    """Canonical string: plain notation, no trailing zeros, '0' for zero."""
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("", "-", "-0"):
        return "0"
    return text


def scaled(text: str, k: Decimal, rounding: str = ROUND_DOWN, places: int = MAX_PLACES) -> tuple[Decimal, bool]:
    """``text × k``; cut to ``places`` decimals when the product has more. Returns (value, was_cut)."""
    value = Decimal(text) * k
    exponent = -value.as_tuple().exponent if value.as_tuple().exponent < 0 else 0
    if exponent > places:
        return value.quantize(Decimal(1).scaleb(-places), rounding=rounding), True
    return value, False


def _usdt_fee(trade: dict[str, Any]) -> Decimal:
    return Decimal(trade.get("fee", "0")) if trade.get("feeCurrency", "USDT") == "USDT" else Decimal(0)


def fact_instant(occurred_at: str, zone: str | None, precision: str) -> datetime:
    """Where the ledger orders a fact: a day-only fact at local midnight, others at their instant."""
    if precision == "day" or "T" not in occurred_at:
        day = datetime.strptime(occurred_at[:10], "%Y-%m-%d")
        tz = ZoneInfo(zone) if zone else timezone.utc
        return day.replace(tzinfo=tz).astimezone(timezone.utc)
    moment = datetime.fromisoformat(occurred_at.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ZoneInfo(zone) if zone else timezone.utc)
    return moment.astimezone(timezone.utc)


def _ordered_trades(trades: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(trades, key=lambda t: fact_instant(t["occurredAt"], t.get("occurredTimeZone"), t["timePrecision"]))


def cash_flow_minimum(trades: list[dict[str, Any]]) -> Decimal:
    """The lowest point of the cumulative cash flow (starting at 0) in the file's own units."""
    running, lowest = Decimal(0), Decimal(0)
    for trade in _ordered_trades(trades):
        total = Decimal(trade["totalValue"])
        fee = _usdt_fee(trade)
        running += (total - fee) if trade["type"] == "sell" else -(total + fee)
        lowest = min(lowest, running)
    return lowest


def max_k(raw: dict[str, Any], cash: Decimal) -> Decimal | None:
    """The largest k that keeps cash >= 0; None when the flow never goes negative."""
    lowest = cash_flow_minimum(raw["ledgerData"]["trades"])
    if lowest >= 0:
        return None
    return (cash / abs(lowest)).quantize(Decimal(1).scaleb(-K_MAX_PLACES), rounding=ROUND_DOWN)


def remap_ids(mapping: dict[str, str], notes: dict[str, Any] | None, excluded: list[str] | None, gold: dict[str, Any] | None):
    notes_out = {mapping[k]: v for k, v in (notes or {}).items() if k in mapping}
    excluded_out = [mapping[k] for k in (excluded or []) if k in mapping]
    gold_out = {mapping[k]: v for k, v in (gold or {}).items() if k in mapping}
    return notes_out, excluded_out, gold_out


def make_demo(
    raw: dict[str, Any],
    k: Decimal,
    cash: Decimal,
    notes: dict[str, dict[str, str]] | None = None,
    now: datetime | None = None,
    id_prefix: str = "demo",
) -> tuple[dict[str, Any], dict[str, str], DemoReport]:
    """Returns (demo backup, old id → new id, report). Raises DemoLedgerError when cash would go negative."""
    now = now or datetime.now(timezone.utc)
    notes = notes or {}
    demo = json.loads(json.dumps(raw))
    data = demo["ledgerData"]
    report = DemoReport()
    id_map: dict[str, str] = {}

    # trades ---------------------------------------------------------------
    for index, trade in enumerate(data["trades"], start=1):
        old_id = trade["id"]
        new_id = f"{id_prefix}-trade-{index:04d}"
        id_map[old_id] = new_id
        trade["id"] = new_id
        quantity, cut_q = scaled(trade["quantity"], k)
        fee, cut_f = scaled(trade.get("fee", "0"), k)
        total, rounded_t = scaled(trade["totalValue"], k, rounding=ROUND_HALF_UP, places=TOTAL_VALUE_PLACES)
        report.values_cut_to_18_places += int(cut_q) + int(cut_f)
        report.total_value_rounded_to_8_places += int(rounded_t)
        price = Decimal(trade["price"])
        if abs(quantity * price - total) > TOTAL_VALUE_TOLERANCE:
            total = (quantity * price).quantize(Decimal(1).scaleb(-TOTAL_VALUE_PLACES), rounding=ROUND_HALF_UP)
            report.total_value_recomputed += 1
        trade["quantity"] = decimal_str(quantity)
        trade["fee"] = decimal_str(fee)
        trade["totalValue"] = decimal_str(total)
        if "quantitySortKey" in trade:
            trade["quantitySortKey"] = decimal_str(quantity)
        if "totalValueSortKey" in trade:
            trade["totalValueSortKey"] = decimal_str(total)
        trade.pop("rawText", None)
        entry = notes.get(old_id)
        if entry and entry.get("text"):
            trade["note"] = entry["text"]
            report.notes_written += 1
            source = entry.get("source", "recalled")
            report.notes_by_source[source] = report.notes_by_source.get(source, 0) + 1
        else:
            trade.pop("note", None)
    report.trades = len(data["trades"])

    # transfers: incoming quantities round up, outgoing round down, so holdings never fall short
    for index, transfer in enumerate(data["assetTransfers"], start=1):
        old_id = transfer["id"]
        transfer["id"] = f"{id_prefix}-transfer-{index:04d}"
        id_map[old_id] = transfer["id"]
        incoming = transfer.get("category") in ("gain", "external-in")
        quantity, cut = scaled(transfer["quantity"], k, rounding=ROUND_UP if incoming else ROUND_DOWN)
        transfer["quantity"] = decimal_str(quantity)
        report.values_cut_to_18_places += int(cut)
        if "networkFee" in transfer:
            network_fee, cut_n = scaled(transfer["networkFee"], k, rounding=ROUND_DOWN)
            transfer["networkFee"] = decimal_str(network_fee)
            report.values_cut_to_18_places += int(cut_n)
        if "note" in transfer:
            transfer.pop("note")
            report.transfer_notes_dropped += 1
    report.transfers = len(data["assetTransfers"])

    # price snapshots: public prices, new ids, notes with digits dropped
    for index, snapshot in enumerate(data["priceSnapshots"], start=1):
        old_id = snapshot["id"]
        snapshot["id"] = f"{id_prefix}-price-{index:04d}"
        id_map[old_id] = snapshot["id"]
        if "note" in snapshot:
            snapshot.pop("note")
            report.snapshot_notes_dropped += 1
    report.price_snapshots = len(data["priceSnapshots"])

    # cash: one opening deposit the day before the first trade
    for event in raw["ledgerData"]["cashEvents"]:
        id_map[event["id"]] = ""  # dropped
    if data["trades"]:
        first = _ordered_trades(data["trades"])[0]
        first_day = datetime.strptime(first["occurredAt"][:10], "%Y-%m-%d").date()
        deposit_day = (first_day - timedelta(days=1)).isoformat()
    else:
        deposit_day = now.date().isoformat()
    stamp = f"{deposit_day}T00:00:00Z"
    data["cashEvents"] = [
        {
            "id": f"{id_prefix}-cash-0001",
            "occurredAt": deposit_day,
            "timePrecision": "day",
            "type": "deposit",
            "currency": "USDT",
            "amount": decimal_str(cash),
            "createdAt": stamp,
            "updatedAt": stamp,
        }
    ]
    report.deposit_date = deposit_day

    # cash must never go below zero
    running, lowest = cash, cash
    for trade in _ordered_trades(data["trades"]):
        total = Decimal(trade["totalValue"])
        fee = _usdt_fee(trade)
        running += (total - fee) if trade["type"] == "sell" else -(total + fee)
        lowest = min(lowest, running)
    if lowest < 0:
        report.cash_never_below_zero = False
        raise DemoLedgerError("cash would go below zero with this k; pick a smaller k (see --show-max-k)")

    stamp_now = now.astimezone(timezone.utc)
    demo["exportedAt"] = stamp_now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{stamp_now.microsecond // 1000:03d}Z"
    return demo, id_map, report


def write_json(payload: Any, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def load_json(path: str | Path | None, default: Any) -> Any:
    if path is None:
        return default
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, InvalidOperation) as error:
        raise DemoLedgerError(f"cannot read {path}: {error}") from None
