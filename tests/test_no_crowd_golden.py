"""54B P-3: with no crowd cache, pages 2 and 3 and the ``look`` command are byte for byte what they were
when batch 53 ended. ``tests/page_snapshots.py`` writes everything the pages show (every HTML block, the
chart's document by SHA-256, every table, button group, tab, expander and chart spec) and ``look``'s
output; ``tests/golden/no_crowd_7774891.txt`` is that text as the code of ``7774891`` wrote it (unpacked
with ``git archive``, first on ``PYTHONPATH``), once, never updated. Streamlit runs in a child process.

55B 〇-6: the snapshot is compared section by section (``### name``). A section a later batch changed on
purpose is listed in that batch's ``CHANGED_ON_PURPOSE_*`` with the reason, and is pinned by a test of its
own below; every other section is still the golden file's, byte for byte."""

from __future__ import annotations

import difflib
import re
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden" / "no_crowd_7774891.txt"

CHANGED_ON_PURPOSE_55 = (
    "page3.zh-CN.overview",  # 55: page 3 said plainly — tags over the light, ⓘ and a sentence in its card, small tables, the model's title, raw records folded
    "page3.zh-CN.first_trade",  # the same page after a trade row is picked
    "page3.zh-CN.first_diary_entry",  # the same page after a diary row is picked
    "page3.en.overview",  # the same three in English
    "page3.en.first_trade",
    "page3.en.first_diary_entry",
)
CHANGED_ON_PURPOSE = (*CHANGED_ON_PURPOSE_55,)


def sections(text: str) -> dict[str, str]:
    parts = re.split(r"^### (.+)$", text, flags=re.M)[1:]
    return dict(zip(parts[::2], parts[1::2]))


@pytest.fixture(scope="module")
def rendered() -> str:
    if find_spec("streamlit") is None:  # not importorskip: that would import Streamlit into this process
        pytest.skip("the [ui] extra is not installed")
    done = subprocess.run([sys.executable, "-m", "tests.page_snapshots"], cwd=ROOT, capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    return done.stdout


def test_without_a_crowd_cache_pages_two_and_three_and_look_are_what_batch_53_left(rendered):
    golden = GOLDEN.read_text(encoding="utf-8")
    now, then = sections(rendered), sections(golden)
    assert list(now) == list(then)
    assert set(CHANGED_ON_PURPOSE) <= set(then)
    for name in then:
        if name in CHANGED_ON_PURPOSE:
            continue
        if now[name] != then[name]:
            print("\n".join(difflib.unified_diff(then[name].splitlines(), now[name].splitlines(), "golden", "now", lineterm="", n=1)))
        assert now[name] == then[name], name
    assert golden.count("### ") == 9 and "### page2.zh-CN" in golden and "### page3.en.first_diary_entry" in golden


# ---------------------------------------------------------------- 55B: what the six page-3 sections mean now


ELEMENT = re.compile(r"^( +)(html|iframe|dataframe|button_group|button|text_area|toggle|tab|expander|chart)[ :]", re.M)


def elements(section: str) -> list[tuple[int, str, str]]:
    """(indent, kind, text) per element in page order; an element's text runs to the next element's line."""
    starts = list(ELEMENT.finditer(section))
    return [(len(m.group(1)), m.group(2), section[m.start():starts[i + 1].start() if i + 1 < len(starts) else len(section)])
            for i, m in enumerate(starts)]


def body(element: tuple[int, str, str]) -> str:
    """An html element's HTML, as ``st.html`` was given it."""
    return element[2].split("html: ", 1)[1].rstrip("\n")


def index_of(items, needle: str) -> int:
    return next(i for i, (_, _, text) in enumerate(items) if needle in text)


@pytest.mark.parametrize("name", CHANGED_ON_PURPOSE_55)
def test_55_page_three_is_53s_with_the_tags_over_the_light_and_its_info_mark_and_sentence(rendered, name):
    from ledger_mirror.i18n import text

    language = name.split(".")[1]
    now, then = elements(sections(rendered)[name]), elements(sections(GOLDEN.read_text(encoding="utf-8"))[name])
    read = index_of(now, '<div class="lm-read">')
    old_light = then[read]
    assert body(old_light).startswith('<div class="lm-card lm-light-card">') and body(old_light).endswith("</div></div>")
    new_light = body(now[read + 1])
    assert new_light.startswith(body(old_light)[: -len("</div>")])  # 53's badge first, then the ⓘ and the program's sentence
    assert 'class="lm-how" tabindex="0"' in new_light and f'<p class="lm-conclusion">{text(language, "plain.too_few.buy", days=30, due=3)}</p>' in new_light
    assert now[:read] + [old_light] + now[read + 2:] == then  # everything else is 53's, byte for byte
