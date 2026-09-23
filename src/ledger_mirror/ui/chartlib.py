"""The one piece of outside code the pages use: TradingView Lightweight Charts™ 5.2.1 (Apache-2.0),
the K-line chart on page 3 (53B S-1).

The file is ``dist/lightweight-charts.standalone.production.js`` from the npm package
``lightweight-charts-5.2.1.tgz``, checked against the registry's sha512 before it was taken out;
its ``LICENSE`` and ``NOTICE`` sit next to it, and ``VERSION`` holds the version and the file's
SHA-256 (a test compares the two). The pages write the file's text straight into the chart's HTML:
nothing is loaded from a URL, at start-up or ever. No Streamlit here."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

LIBRARY_DIR = Path(__file__).resolve().parent / "static" / "lightweight-charts"
LIBRARY_FILE = LIBRARY_DIR / "lightweight-charts.standalone.production.js"


def library_version() -> tuple[str, str]:
    """(version, SHA-256 of the JS file) as ``VERSION`` states them."""
    lines = (LIBRARY_DIR / "VERSION").read_text(encoding="utf-8").splitlines()
    name, version = lines[0].split()
    file_name, algorithm, digest = lines[1].split()
    assert name == "lightweight-charts" and file_name == LIBRARY_FILE.name and algorithm == "sha256", "unexpected VERSION file"
    return version, digest


@lru_cache(maxsize=1)
def library_js() -> str:
    """The library's text, read once per process."""
    return LIBRARY_FILE.read_text(encoding="utf-8")
