"""54B P-3: with no crowd cache, pages 2 and 3 and the ``look`` command are byte for byte what they were
when batch 53 ended. ``tests/page_snapshots.py`` writes everything the pages show (every HTML block, the
chart's document by SHA-256, every table, button group, tab, expander and chart spec) and ``look``'s
output; ``tests/golden/no_crowd_7774891.txt`` is that text as the code of ``7774891`` wrote it (unpacked
with ``git archive``, first on ``PYTHONPATH``), once, never updated. Streamlit runs in a child process.

Since 57B the file is compared ``### `` section by section: a section a batch changed on purpose is listed in
that batch's ``CHANGED_ON_PURPOSE_<batch>`` with the reason, and a test of its own pins what it now means;
every section no batch lists is still byte for byte the golden file's."""

from __future__ import annotations

import difflib
import re
import subprocess
import sys
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden" / "no_crowd_7774891.txt"

# 57B: page 2 in both languages. Pinned by the tests at the end of this file and by tests/test_plain_pages.py.
CHANGED_ON_PURPOSE_57 = {
    "page2.zh-CN": "page 2 reordered: the mood chart before the table (S-1); the table newest first, 20 to a page (S-2); plain words (S-3)",
    "page2.en": "the same page in English, changed with it (57B 〇-8)",
}


def sections(snapshot: str) -> dict[str, str]:
    """``### name`` heading → the section's body, in the file's order."""
    parts = re.split(r"^### (.+)\n", snapshot, flags=re.M)
    assert parts[0] == "", "a snapshot starts with its first heading"
    return dict(zip(parts[1::2], parts[2::2]))


def changed_on_purpose() -> set[str]:
    """Every section any batch lists in its ``CHANGED_ON_PURPOSE_*``."""
    return {name for key, value in globals().items() if key.startswith("CHANGED_ON_PURPOSE_") for name in value}


@lru_cache(maxsize=1)
def snapshot() -> str:
    if find_spec("streamlit") is None:  # not importorskip: that would import Streamlit into this process
        pytest.skip("the [ui] extra is not installed")
    done = subprocess.run([sys.executable, "-m", "tests.page_snapshots"], cwd=ROOT, capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    return done.stdout


def test_without_a_crowd_cache_pages_two_and_three_and_look_are_what_batch_53_left():
    golden = GOLDEN.read_text(encoding="utf-8")
    then, now = sections(golden), sections(snapshot())
    assert "".join(f"### {name}\n{body}" for name, body in then.items()) == golden  # the split loses nothing
    assert list(now) == list(then)
    changed = changed_on_purpose()
    assert changed <= set(then), f"listed but not in the golden file: {changed - set(then)}"
    kept = [name for name in then if name not in changed]
    for name in kept:
        if now[name] != then[name]:
            print("\n".join(difflib.unified_diff(then[name].splitlines(), now[name].splitlines(), f"golden {name}", f"now {name}", lineterm="", n=1)))
    assert [name for name in kept if now[name] != then[name]] == []
    assert golden.count("### ") == 9 and "### page2.zh-CN" in golden and "### page3.en.first_diary_entry" in golden


# ---------------------------------------------------------------- what the sections taken out now mean (57B 〇-7)


@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_without_a_crowd_cache_page_two_has_no_crowd_and_the_chart_before_the_table(language):
    from ledger_mirror.i18n import text

    page = sections(snapshot())[f"page2.{language}"]
    assert "crowd" not in page.lower() and "人群" not in page  # no card, no dot, no word of the crowd
    titles = re.findall(r'<p class="lm-card-title">([^<]*)</p>', page)
    assert titles == [text(language, "mirror.quadrants.title"), text(language, "mirror.table.title")]
    assert page.index("lm-metric-label") < page.index(text(language, "mirror.quadrants.title")) < page.index("chart: ") < page.index(text(language, "mirror.table.title"))
