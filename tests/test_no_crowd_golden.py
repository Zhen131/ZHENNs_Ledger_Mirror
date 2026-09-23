"""54B P-3: with no crowd cache, pages 2 and 3 and the ``look`` command are byte for byte what they were
when batch 53 ended. ``tests/page_snapshots.py`` writes everything the pages show (every HTML block, the
chart's document by SHA-256, every table, button group, tab, expander and chart spec) and ``look``'s
output; ``tests/golden/no_crowd_7774891.txt`` is that text as the code of ``7774891`` wrote it (unpacked
with ``git archive``, first on ``PYTHONPATH``), once, never updated. Streamlit runs in a child process."""

from __future__ import annotations

import difflib
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden" / "no_crowd_7774891.txt"


def test_without_a_crowd_cache_pages_two_and_three_and_look_are_what_batch_53_left():
    if find_spec("streamlit") is None:  # not importorskip: that would import Streamlit into this process
        pytest.skip("the [ui] extra is not installed")
    done = subprocess.run([sys.executable, "-m", "tests.page_snapshots"], cwd=ROOT, capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    golden = GOLDEN.read_text(encoding="utf-8")
    if done.stdout != golden:
        print("\n".join(difflib.unified_diff(golden.splitlines(), done.stdout.splitlines(), "golden", "now", lineterm="", n=1)))
    assert done.stdout == golden
    assert golden.count("### ") == 9 and "### page2.zh-CN" in golden and "### page3.en.first_diary_entry" in golden
