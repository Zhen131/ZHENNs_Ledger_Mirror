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
from html import unescape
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


DATE = re.compile(r'<td class="lm-date">([^<]*)</td>')
WORDS = re.compile(r'<td class="lm-words">([^<]*)</td>')
WHERE = re.compile(r'<p class="lm-pager-where">([^<]*)</p>')


def table_seen(at, step: str) -> dict:
    """What the table's card shows: the page in the page's state, the rows, the pager."""
    from ledger_mirror.ui.pages import TABLE_PAGE_KEY, TABLE_PICK_KEY

    bodies = [body for body in html_bodies(at._tree) if '<table class="lm-table">' in body or "lm-pager-where" in body]
    table = next(body for body in bodies if '<table class="lm-table">' in body)
    prev, following = at.button(key="mirror_table_prev"), at.button(key="mirror_table_next")
    pick = at.selectbox(key=TABLE_PICK_KEY)
    return {
        "step": step, "exception": [str(e.value) for e in at.exception], "page": at.session_state[TABLE_PAGE_KEY],
        "rows": table.count("<tr>") - 1, "heads": table.count("<th"), "dates": DATE.findall(table), "first": [DATE.findall(table)[0], unescape(WORDS.findall(table)[0])],
        "where": next(m.group(1) for body in bodies for m in [WHERE.search(body)] if m),
        "prev": not prev.proto.disabled, "next": not following.proto.disabled, "prev_label": prev.proto.label,
        "pick": pick.value, "pick_label": pick.proto.label,
    }


def pager() -> list[dict]:
    """Page 2 without a crowd cache, in Chinese: next, the eight fields, English and back, the last page picked
    in the box, previous. ``newest`` is the book's newest trade with words, from the trades themselves."""
    from streamlit.testing.v1 import AppTest

    with tempfile.TemporaryDirectory() as folder:
        page_runs.stage(Path(folder))
        data = page_runs.STAGE["data"]
        spoken = data.trades[data.trades["trade_id"].astype(str).isin(set(data.table.loc[data.table["source"] != "silent", "trade_id"].astype(str)))]
        newest = spoken.sort_values("moment_utc").iloc[-1]
        at = AppTest.from_function(mirror_page, default_timeout=60)
        at.run()
        steps = [table_seen(at, "start")]
        at.button(key="mirror_table_next").click().run()
        steps.append(table_seen(at, "next"))
        at.toggle[0].set_value(True).run()
        steps.append(table_seen(at, "eight_fields"))
        page_runs.STAGE["language"] = "en"  # what the sidebar's switch does: the page runs again in English
        at.run()
        steps.append(table_seen(at, "english"))
        page_runs.STAGE["language"] = "zh-CN"
        at.run()
        steps.append(table_seen(at, "back_to_chinese"))
        at.selectbox(key="mirror_table_pick").set_value(3).run()
        steps.append(table_seen(at, "picked_last"))
        at.button(key="mirror_table_prev").click().run()
        steps.append(table_seen(at, "previous"))
    steps[0]["newest"] = [str(newest["occurred_at"])[:10], data.notes[str(newest["trade_id"])]["text"]]
    return steps


def checkup_page():
    from ledger_mirror.ui import pages
    from tests.page_runs import STAGE

    pages.page_checkup(STAGE["data"], STAGE["language"])


def kinds(node) -> list[str]:
    """The kinds of every element under ``node``, in page order."""
    found = [getattr(node, "type", "")]
    for child in getattr(node, "children", {}).values():
        found += kinds(child)
    return found


def checkup_folds() -> list[dict]:
    """Page 1 in both languages: the six cards, and the Details' fold — its label, whether it starts open, what is inside."""
    from streamlit.testing.v1 import AppTest

    seen = []
    with tempfile.TemporaryDirectory() as folder:
        page_runs.stage(Path(folder))
        for language in ("zh-CN", "en"):
            page_runs.STAGE["language"] = language
            at = AppTest.from_function(checkup_page, default_timeout=60)
            at.run()
            folds = at.get("expander")
            inside = html_bodies(folds[0]) if folds else []
            seen.append({
                "language": language, "exception": [str(e.value) for e in at.exception],
                "folds": [[fold.label, fold.proto.expanded] for fold in folds],
                "inside": {"kinds": [k for k in kinds(folds[0]) if k in ("html", "vega_lite_chart")] if folds else [], "html": inside},
                "cards": sum(body.count('<div class="lm-card lm-metric lm-indicator">') for body in html_bodies(at._tree)),
                "cards_inside": sum(body.count("lm-indicator") for body in inside),
            })
    return seen


SCENARIOS = {"crowd_side_by_side": crowd_side_by_side, "pager": pager, "checkup_folds": checkup_folds}


def main(argv: list[str]) -> int:
    page_runs.scripted_model()  # never the real model, whatever the scenario
    print(json.dumps(SCENARIOS[argv[0]](), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
