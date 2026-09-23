"""The chart library (53B S-1): TradingView Lightweight Charts 5.2.1, kept in the repository with its
licence and notice, and exactly the file ``VERSION`` names. Offline; nothing is downloaded here."""

from __future__ import annotations

import hashlib
import tomllib
from pathlib import Path

from ledger_mirror.ui.chartlib import LIBRARY_DIR, LIBRARY_FILE, library_js, library_version

ROOT = Path(__file__).resolve().parents[1]
TRADINGVIEW = "https://www.tradingview.com/"


def test_the_js_file_is_the_one_version_names():
    version, digest = library_version()
    assert version == "5.2.1"
    assert hashlib.sha256(LIBRARY_FILE.read_bytes()).hexdigest() == digest
    assert "TradingView Lightweight Charts™ v5.2.1" in library_js()[:300]  # the file's own licence header


def test_the_licence_and_the_notice_sit_next_to_it():
    licence = (LIBRARY_DIR / "LICENSE").read_text(encoding="utf-8")
    assert "Apache License" in licence and "Version 2.0" in licence and "TradingView, Inc." in licence
    notice = (LIBRARY_DIR / "NOTICE").read_text(encoding="utf-8")
    assert "TradingView Lightweight Charts™" in notice and TRADINGVIEW in notice
    assert sorted(path.name for path in LIBRARY_DIR.iterdir()) == ["LICENSE", "NOTICE", "VERSION", LIBRARY_FILE.name]


def test_the_attribution_logo_is_on_by_default_in_this_build():
    # v5 shows the TradingView logo unless a page turns it off; the chart's HTML never does (test_kline_chart)
    assert "attributionLogo:!0" in library_js()


def test_the_files_travel_with_the_package():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert config["tool"]["setuptools"]["package-data"]["ledger_mirror.ui"] == ["static/lightweight-charts/*", "static/kline_chart.js"]


def test_both_readmes_credit_the_library_and_link_tradingview():
    english = (ROOT / "README.md").read_text(encoding="utf-8")
    chinese = (ROOT / "README.zh.md").read_text(encoding="utf-8")
    assert f"[TradingView Lightweight Charts™]({TRADINGVIEW}) (Apache-2.0)" in english
    assert f"[TradingView Lightweight Charts™]({TRADINGVIEW})（Apache-2.0）" in chinese
    assert "K 线图用的是" in chinese
