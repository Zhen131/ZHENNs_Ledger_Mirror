import json
from datetime import timezone

import pytest

from ledger_mirror.backup import BackupFormatError, parse_backup, trade_moment_utc


def test_sample_loads_with_expected_counts(sample_backup, sample_trades):
    assert len(sample_backup.trades) == 51
    assert sample_backup.binance_symbol("BTC") == "BTCUSDT"
    assert sample_backup.binance_symbol("NOPE") is None
    assert list(sample_trades["moment_utc"]) == sorted(sample_trades["moment_utc"])


def test_envelope_must_have_exact_keys(sample_backup, tmp_path):
    from tests.conftest import SAMPLE

    raw = json.loads(SAMPLE.read_text(encoding="utf-8"))
    raw["extra"] = 1
    with pytest.raises(BackupFormatError):
        parse_backup(raw)


def test_wrong_versions_are_rejected():
    from tests.conftest import SAMPLE

    raw = json.loads(SAMPLE.read_text(encoding="utf-8"))
    raw["backupFormatVersion"] = 2
    with pytest.raises(BackupFormatError):
        parse_backup(raw)
    raw["backupFormatVersion"] = 3
    raw["ledgerSchemaVersion"] = 4
    with pytest.raises(BackupFormatError):
        parse_backup(raw)


def test_second_precision_moment_converts_zone():
    moment = trade_moment_utc("2025-01-20T23:05:00+08:00", "Asia/Shanghai", "second")
    assert moment.tzinfo == timezone.utc
    assert (moment.hour, moment.minute) == (15, 5)


def test_day_precision_moment_is_local_noon():
    shanghai = trade_moment_utc("2025-02-03", "Asia/Shanghai", "day")
    assert (shanghai.hour, shanghai.day) == (4, 3)  # 12:00 +08:00 == 04:00 UTC
    budapest_summer = trade_moment_utc("2026-04-06", "Europe/Budapest", "day")
    assert budapest_summer.hour == 10  # 12:00 +02:00
    no_zone = trade_moment_utc("2026-04-06", None, "day")
    assert no_zone.hour == 12
