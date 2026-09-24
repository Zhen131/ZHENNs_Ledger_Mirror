"""Pages 1 and 2 said plainly (57B): page 2's order, the table newest first 20 to a page, the mood chart's plain
groups, the crowd cards' shorter words; page 1's questions, plain readings and the ⓘ with the literature. The page
pieces are plain functions tested here; the pages themselves run with AppTest in a child process
(``tests/page_runs_57.py``), since this process must never import Streamlit."""

from __future__ import annotations

import json
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest

from ledger_mirror.i18n import text

ROOT = Path(__file__).resolve().parents[1]


def run_pages(scenario: str):
    if find_spec("streamlit") is None:  # not importorskip: that would import Streamlit into this process
        pytest.skip("the [ui] extra is not installed")
    done = subprocess.run([sys.executable, "-m", "tests.page_runs_57", scenario], cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout.splitlines()[-1])


# ---------------------------------------------------------------- S-1: page 2's order


def test_page_two_puts_the_two_crowd_cards_side_by_side_between_the_chart_and_the_table():
    for page in run_pages("crowd_side_by_side"):
        t = lambda key: text(page["language"], key)  # noqa: E731
        assert not page["exception"], page
        assert page["titles"] == [t("mirror.quadrants.title"), t("crowd.buy.title"), t("crowd.sell.title"), t("mirror.table.title")]
        assert [[t("crowd.buy.title")], [t("crowd.sell.title")]] in page["rows"]  # one row of two columns, a card in each
