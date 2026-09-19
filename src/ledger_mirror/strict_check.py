"""A strict re-implementation of the ledger's own import validation.

Mirrors ``src/core/validation/ledgerDataValidator.ts``, ``tradeValidator.ts``
and ``isoDateValidator.ts`` of the ledger (read, never imported): a file that
passes here should be accepted by the ledger's *normal backup restore*. It
is used on generated demo ledgers before anyone tries to import them.

Beyond the ledger's rules, two things this program cares about are checked
too: every ``occurredAt`` / ``recordedAt`` must be today or earlier, and the
per-asset holdings replayed from trades and transfers must never go negative
(the ledger replays positions per custody location, which is stricter; this
is the cheap proxy).
"""

from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ENVELOPE_KEYS = ("backupFormatVersion", "appVersion", "exportedAt", "ledgerSchemaVersion", "ledgerData")
ROOT_KEYS = ("schemaVersion", "assets", "trades", "cashEvents", "assetTransfers", "priceSnapshots", "feeRules")
ASSET_KEYS = ("id", "symbol", "name", "quoteCurrency", "decimals", "binanceMapping", "createdAt", "updatedAt")
BINANCE_MAPPING_KEYS = ("provider", "symbol", "baseAsset", "quoteAsset")
TRADE_KEYS = (
    "id", "occurredAt", "occurredTimeZone", "timePrecision", "type", "assetSymbol", "quantity", "quantitySortKey",
    "price", "totalValue", "totalValueSortKey", "currency", "fee", "feeCurrency", "platform", "feeRuleId", "note",
    "rawText", "createdAt", "updatedAt",
)
CASH_BASE_KEYS = ("id", "occurredAt", "occurredTimeZone", "timePrecision", "type", "currency", "note", "createdAt", "updatedAt")
CASH_FLOW_KEYS = CASH_BASE_KEYS + ("amount",)
CASH_ADJUSTMENT_KEYS = CASH_BASE_KEYS + ("balanceBefore", "targetBalance", "adjustmentAmount")
ASSET_TRANSFER_KEYS = (
    "id", "occurredAt", "occurredTimeZone", "timePrecision", "assetSymbol", "quantity", "category", "reason", "unitPrice",
    "networkFee", "fromLocation", "toLocation", "note", "createdAt", "updatedAt",
)
PRICE_KEYS = ("id", "assetSymbol", "price", "currency", "recordedAt", "occurredTimeZone", "source", "binanceProvenance", "note", "createdAt", "updatedAt")
BINANCE_PROVENANCE_KEYS = ("provider", "symbol", "sourceQuoteCurrency", "fetchedAt")
FEE_RULE_BASE_KEYS = ("id", "name", "platform", "assetSymbol", "status", "type", "currency", "createdAt", "updatedAt", "deactivatedAt", "replacesFeeRuleId")
FIXED_FEE_RULE_KEYS = FEE_RULE_BASE_KEYS + ("amount",)
PERCENTAGE_FEE_RULE_KEYS = FEE_RULE_BASE_KEYS + ("rate",)

DECIMAL_PATTERN = re.compile(r"^-?(?:0|[1-9]\d*)(?:\.\d+)?$")
NEGATIVE_ZERO = re.compile(r"^-0(?:\.0+)?$")
ASSET_SYMBOL_PATTERN = re.compile(r"^[A-Z0-9]{1,32}$")
ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
ISO_DATETIME = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,3})?(?:Z|[+-](\d{2}):(\d{2}))$")
TOTAL_VALUE_TOLERANCE = Decimal("0.01")
CATEGORY_BY_REASON = {
    "deposit": "external-in",
    "withdrawal": "external-out",
    "internal-move": "internal",
    "airdrop": "gain",
    "interest": "gain",
    "platform-gift": "gain",
}
LOCATIONS = ("exchange", "cold-wallet", "cold-wallet-earn")
PRECISIONS = ("day", "minute", "second")


class Errors(list):
    def add(self, path: str, message: str) -> None:
        self.append(f"{path}: {message}")


# ---------------------------------------------------------------- primitives

def valid_calendar(year: int, month: int, day: int) -> bool:
    return 1 <= month <= 12 and 1 <= day <= calendar.monthrange(year, month)[1] if year >= 1 else False


def is_iso_date_or_datetime(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    date_match = ISO_DATE.match(value)
    if date_match:
        return valid_calendar(*(int(g) for g in date_match.groups()))
    match = ISO_DATETIME.match(value)
    if not match:
        return False
    year, month, day, hour, minute, second, off_h, off_m = match.groups()
    return (
        valid_calendar(int(year), int(month), int(day))
        and 0 <= int(hour) <= 23
        and 0 <= int(minute) <= 59
        and 0 <= int(second) <= 59
        and (off_h is None or 0 <= int(off_h) <= 23)
        and (off_m is None or 0 <= int(off_m) <= 59)
    )


def is_technical_timestamp(value: Any) -> bool:
    return isinstance(value, str) and "T" in value and is_iso_date_or_datetime(value)


def parse_instant(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def canonical_decimal(value: Any, path: str, errors: Errors, sign: str = "any") -> Decimal | None:
    if not isinstance(value, str) or not DECIMAL_PATTERN.match(value) or NEGATIVE_ZERO.match(value):
        errors.add(path, "must use the canonical DecimalString grammar")
        return None
    unsigned = value[1:] if value.startswith("-") else value
    integer, _, fraction = unsigned.partition(".")
    significant = len((("" if integer == "0" else integer) + fraction).lstrip("0")) or 1
    if significant > 40 or len(fraction) > 18:
        errors.add(path, "exceeds 40 significant digits or 18 decimal places")
        return None
    number = Decimal(value)
    if sign == "positive" and number <= 0:
        errors.add(path, "must be greater than 0")
        return None
    if sign == "non-negative" and number < 0:
        errors.add(path, "must be non-negative")
        return None
    return number


def check_allowed_keys(record: dict, allowed: tuple[str, ...], path: str, errors: Errors) -> None:
    for key in record:
        if key not in allowed:
            errors.add(f"{path}.{key}", "unknown field")


def check_exact_keys(record: dict, expected: tuple[str, ...], path: str, errors: Errors) -> None:
    check_allowed_keys(record, expected, path, errors)
    for key in expected:
        if key not in record:
            errors.add(f"{path}.{key}", "missing field")


def bounded_string(value: Any, path: str, limit: int, errors: Errors) -> str | None:
    if not isinstance(value, str) or not value:
        errors.add(path, "must be a non-empty string")
        return None
    if value.strip() != value or len(value) > limit:
        errors.add(path, f"must be trimmed and at most {limit} characters")
        return None
    return value


def technical_timestamps(record: dict, path: str, errors: Errors) -> None:
    created, updated = record.get("createdAt"), record.get("updatedAt")
    ok = True
    for name, value in (("createdAt", created), ("updatedAt", updated)):
        if not is_technical_timestamp(value):
            errors.add(f"{path}.{name}", "must be a strict ISO datetime with timezone")
            ok = False
    if ok and parse_instant(updated) < parse_instant(created):
        errors.add(f"{path}.updatedAt", "must not be earlier than createdAt")


def fact_timestamp(value: Any, path: str, errors: Errors, today: date) -> str | None:
    if not is_iso_date_or_datetime(value):
        errors.add(path, "must be a strict ISO date or datetime")
        return None
    day = parse_instant(value).date() if "T" in value else date.fromisoformat(value)
    if day > today:
        errors.add(path, f"is later than today ({today.isoformat()})")
    return value


def occurred_time_zone(record: dict, timestamp: str | None, path: str, errors: Errors) -> None:
    if "occurredTimeZone" not in record:
        return
    zone = record["occurredTimeZone"]
    if not isinstance(zone, str):
        errors.add(f"{path}.occurredTimeZone", "must be an IANA time zone")
        return
    try:
        info = ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError):
        errors.add(f"{path}.occurredTimeZone", "must be an IANA time zone recognized by the runtime")
        return
    if timestamp and re.search(r"(Z|[+-]\d{2}:\d{2})$", timestamp):
        if timestamp.endswith("-00:00"):
            errors.add(path, "offset -00:00 is not a valid stated offset")
            return
        instant = parse_instant(timestamp)
        actual = instant.astimezone(info).utcoffset()
        stated = instant.utcoffset()
        if actual != stated:
            errors.add(path, "offset must match occurredTimeZone at its instant")


def time_precision(value: Any, path: str, errors: Errors) -> None:
    if value not in PRECISIONS:
        errors.add(path, "must be day, minute, or second")


# ---------------------------------------------------------------- collections

def check_asset(record: Any, index: int, errors: Errors) -> str | None:
    path = f"assets[{index}]"
    if not isinstance(record, dict):
        errors.add(path, "must be an object")
        return None
    check_allowed_keys(record, ASSET_KEYS, path, errors)
    bounded_string(record.get("id"), f"{path}.id", 128, errors)
    symbol = record.get("symbol")
    if not (isinstance(symbol, str) and ASSET_SYMBOL_PATTERN.match(symbol) and symbol != "USDT"):
        errors.add(f"{path}.symbol", "must be an uppercase alphanumeric asset symbol other than USDT")
        symbol = None
    if not (isinstance(record.get("name"), str) and record["name"]):
        errors.add(f"{path}.name", "must be a non-empty string")
    if record.get("quoteCurrency") != "USDT":
        errors.add(f"{path}.quoteCurrency", "must be USDT")
    if "decimals" in record:
        decimals = record["decimals"]
        if not (isinstance(decimals, int) and not isinstance(decimals, bool) and decimals >= 0):
            errors.add(f"{path}.decimals", "must be a non-negative integer when provided")
    mapping = record.get("binanceMapping", "missing")
    if mapping == "missing":
        errors.add(f"{path}.binanceMapping", "must be null or an explicit Binance mapping")
    elif mapping is not None:
        if not isinstance(mapping, dict):
            errors.add(f"{path}.binanceMapping", "must be null or an explicit Binance mapping")
        else:
            check_exact_keys(mapping, BINANCE_MAPPING_KEYS, f"{path}.binanceMapping", errors)
            bounded_string(mapping.get("symbol"), f"{path}.binanceMapping.symbol", 64, errors)
            if mapping.get("provider") != "binance":
                errors.add(f"{path}.binanceMapping.provider", "must be binance")
            if mapping.get("quoteAsset") != "USDT":
                errors.add(f"{path}.binanceMapping.quoteAsset", "must be USDT")
            if mapping.get("baseAsset") != symbol:
                errors.add(f"{path}.binanceMapping.baseAsset", "must match the ledger asset symbol")
    technical_timestamps(record, path, errors)
    return symbol


def check_trade(record: Any, index: int, symbols: set[str], fee_rules: dict[str, dict], errors: Errors, today: date) -> dict | None:
    path = f"trades[{index}]"
    if not isinstance(record, dict):
        errors.add(path, "must be an object")
        return None
    check_allowed_keys(record, TRADE_KEYS, path, errors)
    bounded_string(record.get("id"), f"{path}.id", 128, errors)
    fee_currency = bounded_string(record.get("feeCurrency"), f"{path}.feeCurrency", 32, errors)
    occurred = fact_timestamp(record.get("occurredAt"), f"{path}.occurredAt", errors, today)
    occurred_time_zone(record, occurred, path, errors)
    technical_timestamps(record, path, errors)
    time_precision(record.get("timePrecision"), f"{path}.timePrecision", errors)
    if record.get("type") not in ("buy", "sell"):
        errors.add(f"{path}.type", "must be buy or sell")
    asset = record.get("assetSymbol")
    if asset not in symbols:
        errors.add(f"{path}.assetSymbol", f"unknown asset: {asset}")
    quantity = canonical_decimal(record.get("quantity"), f"{path}.quantity", errors, "positive")
    price = canonical_decimal(record.get("price"), f"{path}.price", errors, "positive")
    total = canonical_decimal(record.get("totalValue"), f"{path}.totalValue", errors, "positive")
    fee = canonical_decimal(record.get("fee"), f"{path}.fee", errors, "non-negative")
    for key in ("quantitySortKey", "totalValueSortKey"):
        if key in record:
            canonical_decimal(record[key], f"{path}.{key}", errors)
    if record.get("currency") != "USDT":
        errors.add(f"{path}.currency", "V5 trade currency must be USDT")
    if quantity is not None and price is not None and total is not None:
        if abs(quantity * price - total) > TOTAL_VALUE_TOLERANCE:
            errors.add(f"{path}.totalValue", f"quantity × price differs from totalValue by more than {TOTAL_VALUE_TOLERANCE}")
    if fee is not None and fee_currency is not None:
        if fee == 0 and fee_currency != "USDT":
            errors.add(f"{path}.feeCurrency", "a zero fee must use USDT as feeCurrency")
        elif fee != 0 and fee_currency != "USDT" and fee_currency not in symbols:
            errors.add(f"{path}.feeCurrency", f"unknown fee asset: {fee_currency}")
        if record.get("type") == "buy" and fee != 0 and fee_currency == asset and quantity is not None and fee >= quantity:
            errors.add(f"{path}.fee", "a buy fee paid in the traded asset must be less than quantity")
    for key in ("platform", "feeRuleId"):
        if key in record:
            value = record[key]
            if not (isinstance(value, str) and value and value.strip() == value):
                errors.add(f"{path}.{key}", "must be a non-empty string without surrounding whitespace when provided")
    for key in ("note", "rawText"):
        if key in record and not isinstance(record[key], str):
            errors.add(f"{path}.{key}", "must be a string when provided")
    if "feeRuleId" in record:
        rule_id = record["feeRuleId"]
        rule = fee_rules.get(rule_id)
        if rule is None:
            errors.add(f"{path}.feeRuleId", f"unknown fee rule: {rule_id}")
        elif rule.get("assetSymbol") != asset or rule.get("platform") != record.get("platform"):
            errors.add(f"{path}.feeRuleId", "fee rule must match the trade platform and asset")
    return record


def check_cash_event(record: Any, index: int, errors: Errors, today: date) -> None:
    path = f"cashEvents[{index}]"
    if not isinstance(record, dict):
        errors.add(path, "must be an object")
        return
    kind = record.get("type")
    flow = kind in ("deposit", "withdrawal", "external-expense")
    adjustment = kind == "balance-adjustment"
    check_allowed_keys(record, CASH_ADJUSTMENT_KEYS if adjustment else CASH_FLOW_KEYS if flow else CASH_BASE_KEYS, path, errors)
    if not flow and not adjustment:
        errors.add(f"{path}.type", "cash event type is unsupported")
    bounded_string(record.get("id"), f"{path}.id", 128, errors)
    occurred = fact_timestamp(record.get("occurredAt"), f"{path}.occurredAt", errors, today)
    occurred_time_zone(record, occurred, path, errors)
    time_precision(record.get("timePrecision"), f"{path}.timePrecision", errors)
    if record.get("currency") != "USDT":
        errors.add(f"{path}.currency", "must be USDT")
    if "note" in record and not isinstance(record["note"], str):
        errors.add(f"{path}.note", "must be a string when provided")
    technical_timestamps(record, path, errors)
    if flow:
        canonical_decimal(record.get("amount"), f"{path}.amount", errors, "positive")
    elif adjustment:
        before = canonical_decimal(record.get("balanceBefore"), f"{path}.balanceBefore", errors)
        target = canonical_decimal(record.get("targetBalance"), f"{path}.targetBalance", errors)
        amount = canonical_decimal(record.get("adjustmentAmount"), f"{path}.adjustmentAmount", errors)
        if None not in (before, target, amount) and before + amount != target:
            errors.add(f"{path}.adjustmentAmount", "balanceBefore + adjustmentAmount must equal targetBalance")


def check_asset_transfer(record: Any, index: int, symbols: set[str], errors: Errors, today: date) -> dict | None:
    path = f"assetTransfers[{index}]"
    if not isinstance(record, dict):
        errors.add(path, "must be an object")
        return None
    check_allowed_keys(record, ASSET_TRANSFER_KEYS, path, errors)
    bounded_string(record.get("id"), f"{path}.id", 128, errors)
    occurred = fact_timestamp(record.get("occurredAt"), f"{path}.occurredAt", errors, today)
    occurred_time_zone(record, occurred, path, errors)
    time_precision(record.get("timePrecision"), f"{path}.timePrecision", errors)
    asset = record.get("assetSymbol")
    if not (isinstance(asset, str) and ASSET_SYMBOL_PATTERN.match(asset) and asset != "USDT"):
        errors.add(f"{path}.assetSymbol", "must be an uppercase alphanumeric asset symbol other than USDT")
    elif asset not in symbols:
        errors.add(f"{path}.assetSymbol", f"unknown asset: {asset}")
    canonical_decimal(record.get("quantity"), f"{path}.quantity", errors, "positive")
    category, reason = record.get("category"), record.get("reason")
    if category not in ("internal", "external-in", "external-out", "gain"):
        errors.add(f"{path}.category", "must be internal, external-in, external-out, or gain")
    if reason not in CATEGORY_BY_REASON:
        errors.add(f"{path}.reason", "uses an unsupported asset transfer reason")
    elif category in ("internal", "external-in", "external-out", "gain") and CATEGORY_BY_REASON[reason] != category:
        errors.add(f"{path}.reason", f"{reason} is not valid for {category}")
    if "unitPrice" in record:
        canonical_decimal(record["unitPrice"], f"{path}.unitPrice", errors, "positive")
    if "networkFee" in record:
        canonical_decimal(record["networkFee"], f"{path}.networkFee", errors, "positive")
    for key in ("fromLocation", "toLocation"):
        if key in record and record[key] not in LOCATIONS:
            errors.add(f"{path}.{key}", "must be exchange, cold-wallet, or cold-wallet-earn")
    if "note" in record and not isinstance(record["note"], str):
        errors.add(f"{path}.note", "must be a string when provided")
    technical_timestamps(record, path, errors)

    def require(key: str) -> None:
        if key not in record:
            errors.add(f"{path}.{key}", "is required for this asset transfer category")

    def forbid(key: str) -> None:
        if key in record:
            errors.add(f"{path}.{key}", "must be absent for this asset transfer category")

    if category == "internal":
        require("fromLocation"); require("toLocation"); forbid("unitPrice")
        if record.get("fromLocation") is not None and record.get("fromLocation") == record.get("toLocation"):
            errors.add(f"{path}.toLocation", "internal toLocation must differ from fromLocation")
    elif category == "external-in":
        forbid("fromLocation"); require("toLocation"); require("unitPrice"); forbid("networkFee")
    elif category == "external-out":
        require("fromLocation"); forbid("toLocation"); forbid("unitPrice")
    elif category == "gain":
        forbid("fromLocation"); require("toLocation"); require("unitPrice"); forbid("networkFee")
    return record


def check_price_snapshot(record: Any, index: int, symbols: set[str], errors: Errors, today: date) -> None:
    path = f"priceSnapshots[{index}]"
    if not isinstance(record, dict):
        errors.add(path, "must be an object")
        return
    check_allowed_keys(record, PRICE_KEYS, path, errors)
    bounded_string(record.get("id"), f"{path}.id", 128, errors)
    recorded = fact_timestamp(record.get("recordedAt"), f"{path}.recordedAt", errors, today)
    occurred_time_zone(record, recorded, path, errors)
    technical_timestamps(record, path, errors)
    canonical_decimal(record.get("price"), f"{path}.price", errors, "positive")
    if record.get("currency") != "USDT":
        errors.add(f"{path}.currency", "V5 price currency must be USDT")
    if record.get("assetSymbol") not in symbols:
        errors.add(f"{path}.assetSymbol", f"unknown asset: {record.get('assetSymbol')}")
    if "binanceProvenance" in record:
        provenance = record["binanceProvenance"]
        if not isinstance(provenance, dict):
            errors.add(f"{path}.binanceProvenance", "must be an object")
        else:
            check_exact_keys(provenance, BINANCE_PROVENANCE_KEYS, f"{path}.binanceProvenance", errors)
            bounded_string(provenance.get("symbol"), f"{path}.binanceProvenance.symbol", 64, errors)
            if not is_technical_timestamp(provenance.get("fetchedAt")):
                errors.add(f"{path}.binanceProvenance.fetchedAt", "must be a strict ISO datetime with timezone")
            if provenance.get("provider") != "binance" or provenance.get("sourceQuoteCurrency") != "USDT":
                errors.add(f"{path}.binanceProvenance", "must use binance and USDT")
    if "note" in record and not isinstance(record["note"], str):
        errors.add(f"{path}.note", "must be a string when provided")


def check_fee_rule(record: Any, index: int, symbols: set[str], errors: Errors) -> None:
    path = f"feeRules[{index}]"
    if not isinstance(record, dict):
        errors.add(path, "must be an object")
        return
    kind = record.get("type")
    check_allowed_keys(record, FIXED_FEE_RULE_KEYS if kind == "fixed" else PERCENTAGE_FEE_RULE_KEYS if kind == "percentage" else FEE_RULE_BASE_KEYS, path, errors)
    bounded_string(record.get("id"), f"{path}.id", 128, errors)
    if not (isinstance(record.get("name"), str) and record["name"]):
        errors.add(f"{path}.name", "must be a non-empty string")
    platform = record.get("platform")
    if not (isinstance(platform, str) and platform and platform.strip() == platform):
        errors.add(f"{path}.platform", "must be a non-empty trimmed string")
    asset = record.get("assetSymbol")
    if not (isinstance(asset, str) and ASSET_SYMBOL_PATTERN.match(asset) and asset != "USDT"):
        errors.add(f"{path}.assetSymbol", "must be an uppercase alphanumeric asset symbol other than USDT")
    elif asset not in symbols:
        errors.add(f"{path}.assetSymbol", f"unknown asset: {asset}")
    technical_timestamps(record, path, errors)
    status = record.get("status")
    if status not in ("active", "inactive"):
        errors.add(f"{path}.status", "must be active or inactive")
    has_deactivated = "deactivatedAt" in record
    if has_deactivated and not is_technical_timestamp(record["deactivatedAt"]):
        errors.add(f"{path}.deactivatedAt", "must be a strict ISO datetime with timezone")
    if status == "active" and has_deactivated:
        errors.add(f"{path}.deactivatedAt", "an active fee rule cannot have deactivatedAt")
    if status == "inactive" and not has_deactivated:
        errors.add(f"{path}.deactivatedAt", "an inactive fee rule must have deactivatedAt")
    if record.get("currency") != "USDT":
        errors.add(f"{path}.currency", "must be USDT")
    if kind == "fixed":
        canonical_decimal(record.get("amount"), f"{path}.amount", errors, "non-negative")
    elif kind == "percentage":
        canonical_decimal(record.get("rate"), f"{path}.rate", errors, "non-negative")
    else:
        errors.add(f"{path}.type", "must be fixed or percentage")
    if "replacesFeeRuleId" in record:
        bounded_string(record["replacesFeeRuleId"], f"{path}.replacesFeeRuleId", 128, errors)


def check_fee_rule_links(rules: list[dict], errors: Errors) -> None:
    by_id = {rule.get("id"): rule for rule in rules if isinstance(rule, dict)}
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict) or "replacesFeeRuleId" not in rule:
            continue
        replaced = by_id.get(rule["replacesFeeRuleId"])
        path = f"feeRules[{index}].replacesFeeRuleId"
        if replaced is None:
            errors.add(path, "unknown replaced fee rule")
        elif (
            replaced.get("id") == rule.get("id")
            or replaced.get("status") != "inactive"
            or replaced.get("platform") != rule.get("platform")
            or replaced.get("assetSymbol") != rule.get("assetSymbol")
        ):
            errors.add(path, "a replacement must reference a different inactive rule with the same platform and asset")
        visited, current = set(), rule
        while current is not None and "replacesFeeRuleId" in current:
            if current.get("id") in visited:
                errors.add(path, "fee rule replacement links must not form a cycle")
                break
            visited.add(current.get("id"))
            current = by_id.get(current["replacesFeeRuleId"])


def check_holdings_timeline(trades: list[dict], transfers: list[dict], errors: Errors) -> None:
    """Per-asset quantity replay (trades + transfers); a proxy for the ledger's per-location replay."""
    events: list[tuple[str, int, str, Decimal]] = []  # (occurredAt key, order, asset, delta)
    order = 0
    for trade in trades:
        try:
            quantity = Decimal(trade["quantity"])
        except (KeyError, InvalidOperation, TypeError):
            return
        fee = Decimal(trade.get("fee", "0")) if DECIMAL_PATTERN.match(str(trade.get("fee", "0"))) else Decimal(0)
        delta = quantity if trade.get("type") == "buy" else -quantity
        if trade.get("feeCurrency") == trade.get("assetSymbol"):
            delta -= fee
        events.append((_sort_instant(str(trade.get("occurredAt", "")), trade.get("occurredTimeZone")), str(trade.get("occurredAt", "")), order, str(trade.get("assetSymbol")), delta))
        order += 1
    for transfer in transfers:
        try:
            quantity = Decimal(transfer["quantity"])
        except (KeyError, InvalidOperation, TypeError):
            return
        category = transfer.get("category")
        delta = quantity if category in ("gain", "external-in") else -quantity if category == "external-out" else Decimal(0)
        if "networkFee" in transfer and DECIMAL_PATTERN.match(str(transfer["networkFee"])):
            delta -= Decimal(transfer["networkFee"])
        events.append((_sort_instant(str(transfer.get("occurredAt", "")), transfer.get("occurredTimeZone")), str(transfer.get("occurredAt", "")), order, str(transfer.get("assetSymbol")), delta))
        order += 1
    held: dict[str, Decimal] = {}
    for _, key, _, asset, delta in sorted(events, key=lambda e: (e[0], e[2])):
        held[asset] = held.get(asset, Decimal(0)) + delta
        if held[asset] < 0:
            errors.add(f"holdings.{asset}", f"goes negative at {key} (per-asset replay of trades and transfers)")
            return


def _sort_instant(value: str, zone: Any = None) -> datetime:
    """A day-only fact sorts at local midnight (the ledger's rule); others at their instant."""
    try:
        if "T" in value:
            return parse_instant(value).astimezone(timezone.utc)
        day = datetime.fromisoformat(value)
        try:
            tz = ZoneInfo(zone) if isinstance(zone, str) else timezone.utc
        except (ZoneInfoNotFoundError, ValueError):
            tz = timezone.utc
        return day.replace(tzinfo=tz).astimezone(timezone.utc)
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------- entry point

def strict_check(raw: Any, today: date | None = None) -> list[str]:
    """Every problem found, as ``path: message``. Empty means the file should import."""
    today = today or datetime.now(timezone.utc).date()
    errors = Errors()
    if not isinstance(raw, dict):
        return ["backup: must be an object"]
    if tuple(raw.keys()) != ENVELOPE_KEYS:
        errors.add("backup", f"must have exactly these keys in order: {ENVELOPE_KEYS}")
    if raw.get("backupFormatVersion") != 3:
        errors.add("backupFormatVersion", "must be 3")
    if raw.get("ledgerSchemaVersion") != 5:
        errors.add("ledgerSchemaVersion", "must be 5")
    bounded_string(raw.get("appVersion"), "appVersion", 128, errors)
    if not is_technical_timestamp(raw.get("exportedAt")):
        errors.add("exportedAt", "must be an ISO datetime with timezone")
    data = raw.get("ledgerData")
    if not isinstance(data, dict):
        errors.add("ledgerData", "must be an object")
        return list(errors)
    check_exact_keys(data, ROOT_KEYS, "ledgerData", errors)
    if data.get("schemaVersion") != 5:
        errors.add("ledgerData.schemaVersion", "must be 5")
    collections: dict[str, list] = {}
    for name in ROOT_KEYS[1:]:
        value = data.get(name)
        if not isinstance(value, list):
            errors.add(f"ledgerData.{name}", "must be an array")
            return list(errors)
        collections[name] = value

    symbols: set[str] = set()
    seen_symbols: dict[str, int] = {}
    for index, asset in enumerate(collections["assets"]):
        symbol = check_asset(asset, index, errors)
        if symbol:
            if symbol in seen_symbols:
                errors.add(f"assets[{index}].symbol", f"duplicate asset symbol; first used at assets[{seen_symbols[symbol]}]")
            seen_symbols.setdefault(symbol, index)
            symbols.add(symbol)
    for index, rule in enumerate(collections["feeRules"]):
        check_fee_rule(rule, index, symbols, errors)
    check_fee_rule_links(collections["feeRules"], errors)
    fee_rules = {rule.get("id"): rule for rule in collections["feeRules"] if isinstance(rule, dict)}
    trades = [t for index, t in enumerate(collections["trades"]) if check_trade(t, index, symbols, fee_rules, errors, today)]
    for index, event in enumerate(collections["cashEvents"]):
        check_cash_event(event, index, errors, today)
    transfers = [t for index, t in enumerate(collections["assetTransfers"]) if check_asset_transfer(t, index, symbols, errors, today)]
    for index, snapshot in enumerate(collections["priceSnapshots"]):
        check_price_snapshot(snapshot, index, symbols, errors, today)

    first_use: dict[Any, str] = {}
    for name, items in collections.items():
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            identifier = item.get("id")
            path = f"{name}[{index}].id"
            if identifier in first_use:
                errors.add(path, f"duplicate id; first used at {first_use[identifier]}")
            else:
                first_use[identifier] = path
    if not errors:
        check_holdings_timeline(trades, transfers, errors)
    return list(errors)


def strict_check_report(problems: list[str], limit: int = 30) -> str:
    if not problems:
        return "strict-check: no problems found"
    lines = [f"strict-check: {len(problems)} problem(s)"]
    lines.extend(f"  {p}" for p in problems[:limit])
    if len(problems) > limit:
        lines.append(f"  … {len(problems) - limit} more")
    return "\n".join(lines)
