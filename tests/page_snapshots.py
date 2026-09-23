"""Pages 2 and 3 and the ``look`` command as one text snapshot, for 54B P-3: with no crowd cache they must
be byte for byte what they were when batch 53 ended. ``tests/golden/no_crowd_7774891.txt`` was written
once by running this file against the code of ``7774891`` (53's last commit, unpacked with ``git archive``
and put first on ``PYTHONPATH``) and is never updated.

Run as ``python -m tests.page_snapshots`` in a child process (the pages import Streamlit). Everything the
pages put on screen is written out in page order: every HTML block, the chart's document (its length and
SHA-256: the chart library alone is 198 KB), every table as CSV, every button group, tab, expander and
chart spec. The sample backup and diary, the linear fake candles, a scripted model; the byline's seconds
are the only thing that is not the data's, so they are written as ``N``."""

from __future__ import annotations

import hashlib
import io
import re
import sys
import tempfile
from contextlib import redirect_stdout
from datetime import timedelta
from pathlib import Path

from tests import page_runs
from tests.conftest import SAMPLE, utc, write_cached_candles
from tests.test_journal import JOURNAL, JOURNAL_FIELDS
from tests.test_no_journal_golden import FIXED_NOW, NOTE
from tests.test_ui_data import write_fields

SECONDS = re.compile(r"(· )\d+( s</p>| 秒</p>)")
LOOK_ID = re.compile(r"_[0-9a-f]{10}(?![0-9a-z])")  # page 3's widget keys carry a hash of the look's key, which holds the backup's path


def mirror_page():
    from ledger_mirror.ui import pages
    from tests.page_runs import STAGE

    pages.page_mirror(STAGE["data"], STAGE["language"])


def dump(node, lines: list[str], depth: int = 0) -> None:
    """One line (or block) per element, in page order."""
    pad = "  " * depth
    kind = getattr(node, "type", type(node).__name__)
    proto = getattr(node, "proto", None)
    if kind == "html":
        lines.append(f"{pad}html: {SECONDS.sub(r'\1N\2', proto.body)}")
    elif kind == "iframe":
        doc = proto.srcdoc.encode("utf-8")
        lines.append(f"{pad}iframe: {len(doc)} bytes sha256 {hashlib.sha256(doc).hexdigest()}")
    elif kind == "dataframe":
        lines.append(f"{pad}dataframe {LOOK_ID.sub('_<look>', node.key)}:\n{node.value.to_csv(index=False)}")
    elif kind == "button_group":
        lines.append(f"{pad}button_group {LOOK_ID.sub('_<look>', node.key)}: options {[o.content for o in proto.options]} value {node.value!r}")
    elif kind in ("button", "text_area", "toggle"):
        lines.append(f"{pad}{kind}: {proto.label!r} value {getattr(node, 'value', None)!r}")
    elif kind == "tab":
        lines.append(f"{pad}tab: {node.label}")
    elif kind == "expander":
        lines.append(f"{pad}expander: {node.label} expanded {proto.expanded}")
    elif kind == "vega_lite_chart":
        lines.append(f"{pad}chart: {proto.spec}")
    elif proto is not None and kind not in ("main", "sidebar", "event", "flex_container", "column", "tab_container", "vertical", "horizontal"):
        lines.append(f"{pad}{kind}")
    for child in getattr(node, "children", {}).values():
        dump(child, lines, depth + 1)


def page_text(at) -> str:
    lines: list[str] = []
    dump(at._tree, lines)
    assert not at.exception, [e.value for e in at.exception]
    return "\n".join(lines)


def cli_look(folder: Path) -> str:
    from ledger_mirror import outcomes
    from ledger_mirror.cli import main

    fields = folder / "cli_fields.jsonl"
    from ledger_mirror.backup import load_backup

    write_fields(fields, load_backup(SAMPLE))
    data_dir = folder / "cli"
    write_cached_candles(data_dir, ("BTC", "SOL", "ETH", "DOGE"), utc(2024, 12, 1), FIXED_NOW)
    outcomes.coverage_window = lambda moments, days: (min(moments) - timedelta(days=1), FIXED_NOW)
    out = io.StringIO()
    with redirect_stdout(out):
        code = main(["--data-dir", str(data_dir), "--offline", "look", str(SAMPLE), NOTE, "--fields", str(fields),
                     "--journal", str(JOURNAL), "--journal-fields", str(JOURNAL_FIELDS)])
    assert code == 0
    return out.getvalue()


def render() -> str:
    from streamlit.testing.v1 import AppTest

    sys.modules.setdefault("tests.page_runs", page_runs)
    page_runs.scripted_model()
    parts: list[tuple[str, str]] = []
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        parts.append(("cli.look.diary", cli_look(folder)))
        page_runs.stage(folder)
        stage = page_runs.STAGE
        for language in ("zh-CN", "en"):
            stage["language"] = language
            at = AppTest.from_function(page_runs.look_page, default_timeout=60)
            at.run()
            at.text_area(key="look_thought").input(NOTE)
            at.button[0].click().run()
            parts.append((f"page3.{language}.overview", page_text(at)))
            page_runs.pick_row(at, "moments_trades_", 0)
            parts.append((f"page3.{language}.first_trade", page_text(at)))
            page_runs.pick_row(at, "moments_journal_", 0)
            parts.append((f"page3.{language}.first_diary_entry", page_text(at)))
            mirror = AppTest.from_function(mirror_page, default_timeout=60)
            mirror.run()
            parts.append((f"page2.{language}", page_text(mirror)))
    return "".join(f"### {name}\n{body}\n" for name, body in parts)


if __name__ == "__main__":
    sys.stdout.write(render())
