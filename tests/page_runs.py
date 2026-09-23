"""Page 3 driven by Streamlit's AppTest (no browser), for ``tests/test_look_state.py``.

Run as ``python -m tests.page_runs <scenario>`` in a child process: the pages import Streamlit, and the
data-layer tests assert the test process never does. The sample backup and diary, the linear fake
candles, a scripted model that counts its calls. The last line printed is a JSON list: what the page
showed after each step."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from ledger_mirror.agents.client import LocalModel
from ledger_mirror.backup import load_backup
from ledger_mirror.prices import CandleStore
from ledger_mirror.ui.state import THOUGHT_KEY
from tests.conftest import SAMPLE, CountingFetcher, linear_candles
from tests.test_journal import JOURNAL, JOURNAL_FIELDS
from tests.test_no_journal_golden import FIELDS, FIXED_NOW, NOTE
from tests.test_ui_data import write_fields

STAGE: dict = {}  # what the page script reads: the data, the language, the backup
CALLS: list[str] = []


def look_page():
    from ledger_mirror.ui import pages
    from tests.page_runs import STAGE

    pages.page_look(STAGE["data"], None, STAGE["language"], backup=STAGE["backup"])


def scripted_model() -> None:
    def chat_json(self, agent, system, user, schema, temperature, seed=7):
        CALLS.append(agent)
        return FIELDS[agent]

    def chat_text(self, agent, system, user, temperature, seed=7):
        CALLS.append(agent)
        return "You have been here 3 times before, judging by what you wrote."

    LocalModel.chat_json = chat_json
    LocalModel.chat_text = chat_text


def stage(folder: Path, language: str = "zh-CN") -> None:
    from ledger_mirror.ui.data import load_demo

    fetcher = CountingFetcher(linear_candles)
    store = CandleStore(folder, fetchers={"binance": fetcher, "okx": fetcher})
    write_fields(folder / "notes_fields.jsonl", load_backup(SAMPLE))
    data = load_demo(SAMPLE, folder, fields=folder / "notes_fields.jsonl", store=store, now=FIXED_NOW, journal=JOURNAL, journal_fields=JOURNAL_FIELDS)
    STAGE.update(data=data, language=language, backup=str(SAMPLE))


def seen(at, step: str) -> dict:
    html = "\n".join(element.proto.body for element in at.get("html"))
    return {
        "step": step,
        "calls": len(CALLS),
        "light": "lm-light-card" in html,
        "exception": [str(e.value) for e in at.exception],
        "thought": at.text_area(key=THOUGHT_KEY).value,
    }


def keeps_the_look(at) -> list[dict]:
    steps = []
    at.text_area(key=THOUGHT_KEY).input(NOTE)
    at.button[0].click().run()
    steps.append(seen(at, "press"))
    at.run()  # a rerun without a press, as any other click causes
    steps.append(seen(at, "rerun"))
    STAGE["language"] = "en"  # what the sidebar's switch does: the page runs again in English
    at.run()
    steps.append(seen(at, "english"))
    STAGE["language"] = "zh-CN"
    at.run()
    steps.append(seen(at, "back_to_chinese"))
    at.text_area(key=THOUGHT_KEY).input("").run()
    steps.append(seen(at, "box_emptied"))
    return steps


SCENARIOS = {"keeps_the_look": keeps_the_look}


def main(argv: list[str]) -> int:
    from streamlit.testing.v1 import AppTest

    sys.modules["tests.page_runs"] = sys.modules[__name__]  # run as __main__: the page script must see this STAGE
    scripted_model()
    with tempfile.TemporaryDirectory() as folder:
        stage(Path(folder))
        at = AppTest.from_function(look_page, default_timeout=60)
        at.run()
        print(json.dumps(SCENARIOS[argv[0]](at), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
