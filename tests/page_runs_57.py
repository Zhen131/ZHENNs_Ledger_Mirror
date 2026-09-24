"""Pages 1 and 2 driven by Streamlit's AppTest (no browser), for ``tests/test_plain_pages.py`` (57B).

Run as ``python -m tests.page_runs_57 <scenario>`` in a child process: the pages import Streamlit, and the
data-layer tests assert the test process never does. The stage is ``tests/page_runs.py``'s: the sample with its
diary on the linear fake candles, a made-up crowd cache when a scenario asks for one. The last line printed is a
JSON value: what the page showed."""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

from tests import page_runs
from tests.test_no_journal_golden import FIXED_NOW

TITLE = re.compile(r'<p class="lm-card-title">([^<]*)</p>')


def mirror_page():
    from ledger_mirror.ui import pages
    from tests.page_runs import STAGE

    pages.page_mirror(STAGE["data"], STAGE["language"])


def html_bodies(node) -> list[str]:
    """Every HTML block under ``node``, in page order."""
    bodies = [node.proto.body] if getattr(node, "type", "") == "html" else []
    for child in getattr(node, "children", {}).values():
        bodies += html_bodies(child)
    return bodies


def titles(bodies: list[str]) -> list[str]:
    return [m.group(1) for body in bodies for m in [TITLE.search(body)] if m]


def column_rows(node) -> list[list]:
    """Every block whose children are columns (one ``st.columns`` call), as its columns, in page order."""
    children = list(getattr(node, "children", {}).values())
    rows = [children] if children and all(getattr(child, "type", "") == "column" for child in children) else []
    for child in children:
        rows += column_rows(child)
    return rows


def crowd_side_by_side() -> list[dict]:
    """Page 2 with a made-up crowd cache: which card titles share a row of columns."""
    from streamlit.testing.v1 import AppTest

    seen = []
    with tempfile.TemporaryDirectory() as folder:
        page_runs.stage(Path(folder), crowd_until=FIXED_NOW.date())
        for language in ("zh-CN", "en"):
            page_runs.STAGE["language"] = language
            at = AppTest.from_function(mirror_page, default_timeout=60)
            at.run()
            rows = [[titles(html_bodies(column)) for column in columns] for columns in column_rows(at._tree)]
            seen.append({"language": language, "exception": [str(e.value) for e in at.exception], "rows": rows, "titles": titles(html_bodies(at._tree))})
    return seen


SCENARIOS = {"crowd_side_by_side": crowd_side_by_side}


def main(argv: list[str]) -> int:
    page_runs.scripted_model()  # never the real model, whatever the scenario
    print(json.dumps(SCENARIOS[argv[0]](), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
