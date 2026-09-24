"""Page 3 said plainly (55B), driven by Streamlit's AppTest in a child process, for ``tests/test_page3_plain.py``.

Run as ``python -m tests.page3_plain_runs <scenario>``: the sample with its diary on fake candles (``page_runs.stage``),
a scripted model. The last line printed is a JSON list: per language, the HTML the page shows outside the folded
raw records and inside them, in page order."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from ledger_mirror.agents.client import LocalModel
from ledger_mirror.ui.state import THOUGHT_KEY
from tests import page_runs
from tests.test_no_journal_golden import FIELDS, NOTE


def advising_model() -> None:
    """A model whose paragraph never passes: advice, then advice again — the page falls back to the template."""
    LocalModel.chat_json = lambda self, agent, system, user, schema, temperature, seed=7: FIELDS[agent]
    LocalModel.chat_text = lambda self, agent, system, user, temperature, seed=7: "You should wait."


def bodies(node, inside: bool = False, out: list | None = None) -> list[tuple[bool, str]]:
    """(inside the expander?, html) for every html element, in page order."""
    out = [] if out is None else out
    kind = getattr(node, "type", "")
    if kind == "html":
        out.append((inside, node.proto.body))
    for child in getattr(node, "children", {}).values():
        bodies(child, inside or kind == "expander", out)
    return out


def shown(model: str) -> list[dict]:
    from streamlit.testing.v1 import AppTest

    advising_model() if model == "advising" else page_runs.scripted_model()
    seen = []
    with tempfile.TemporaryDirectory() as folder:
        page_runs.stage(Path(folder))
        for language in ("zh-CN", "en"):
            page_runs.STAGE["language"] = language
            at = AppTest.from_function(page_runs.look_page, default_timeout=60)
            at.run()
            at.text_area(key=THOUGHT_KEY).input(NOTE)
            at.button[0].click().run()
            pieces = bodies(at._tree)
            seen.append({
                "language": language, "exception": [str(e.value) for e in at.exception],
                "top": [html for inside, html in pieces if not inside], "folded": [html for inside, html in pieces if inside],
                "expanders": [(e.label, e.proto.expanded) for e in at.expander],
            })
    return seen


if __name__ == "__main__":
    print(json.dumps(shown(sys.argv[1]), ensure_ascii=False))
