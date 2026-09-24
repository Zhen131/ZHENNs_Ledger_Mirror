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
        return "You have been here before, judging by what you wrote."  # no number: the model may write none (55B 第五节 S-8)

    LocalModel.chat_json = chat_json
    LocalModel.chat_text = chat_text


def stage(folder: Path, language: str = "zh-CN", crowd_until=None) -> None:
    """The sample with its diary on fake candles; with ``crowd_until`` (a date) a made-up crowd cache up to that day."""
    from ledger_mirror.ui.data import load_demo

    if crowd_until is not None:
        from tests.test_crowd_data import write_made_up_cache

        write_made_up_cache(folder, crowd_until)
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


def chart_seen(at) -> dict | None:
    """What the chart on screen draws, read back from the iframe's data; None when there is no chart."""
    import re

    frames = at.get("iframe")
    if not frames:
        return None
    found = re.search(r'<script type="application/json" id="kline-data">(.*?)</script>', frames[0].proto.srcdoc, re.S)
    data = json.loads(found.group(1))
    return {"around": data["intraday"], "price": (data["priceLine"] or {}).get("price"), "marks": [m["id"] for m in data["marks"]],
            "texts": [m["text"] for m in data["marks"] if m["text"]]}


def widget(at, kind: str, prefix: str):
    return next(w for w in at.get(kind) if (w.key or "").startswith(prefix))


def pick_row(at, prefix: str, row: int) -> None:
    """What the browser sends when a row of the list is clicked: the dataframe's selection, one row."""
    from streamlit.proto.WidgetStates_pb2 import WidgetState

    frame = widget(at, "dataframe", prefix)
    states = at._tree.get_widget_states()
    state = WidgetState()
    state.id = frame.proto.id
    state.string_value = json.dumps({"selection": {"rows": [row], "columns": [], "cells": []}})
    states.widgets.append(state)
    at._run(states)


def cards_as_before(at) -> bool:
    """Each result card on the page is, byte for byte, one of ``look_result_html``'s pieces for the look on screen."""
    from ledger_mirror.ui import components
    from ledger_mirror.ui.state import RESULTS_KEY, SHOWN_KEY

    shown = at.session_state[SHOWN_KEY]
    pieces = components.look_result_html(at.session_state[RESULTS_KEY][shown], shown[1])
    bodies = [element.proto.body for element in at.get("html")]
    return all(bodies.count(piece) == 1 for piece in pieces)


def step(at, name: str) -> dict:
    html = "\n".join(element.proto.body for element in at.get("html"))
    return {**seen(at, name), "cards": cards_as_before(at), "chart": chart_seen(at), "asset": widget(at, "button_group", "kline_asset_").value,
            "mode": widget(at, "button_group", "kline_mode_").value, "tabs": [tab.label for tab in at.get("tab")],
            "lists": [frame.key.split("_")[1] for frame in at.get("dataframe")], "focus": "lm-kline-focus" in html,
            "caption": "这是过去的你，不是未来的 K 线。" in html}


def clicks_around(at) -> list[dict]:
    """P-1: one press, then the list, the asset buttons, back to the overview, the switch, the other tab."""
    steps = []
    at.text_area(key=THOUGHT_KEY).input(NOTE)
    at.button[0].click().run()
    steps.append(step(at, "press"))
    pick_row(at, "moments_trades_", 0)  # the newest similar trade
    steps.append(step(at, "trade_row"))
    widget(at, "button_group", "kline_asset_").set_value("SOL").run()
    steps.append(step(at, "asset_sol"))
    pick_row(at, "moments_journal_", 0)  # the diary tab's first row (tabs switch in the browser without a rerun)
    steps.append(step(at, "diary_row"))
    widget(at, "button", "kline_back_").click().run()
    steps.append(step(at, "back"))
    widget(at, "button_group", "kline_mode_").set_value("around").run()
    steps.append(step(at, "switch_around"))
    at.run()
    steps.append(step(at, "rerun"))
    return steps


def banner_on_every_page(name: str, *extra: str) -> list[dict]:
    """The whole app (``ui/app.py``) on a copy of the sample named ``name``: is the banner on each of the three pages?"""
    import shutil

    from streamlit.testing.v1 import AppTest

    import ledger_mirror.ui.app as app

    seen_pages = []
    with tempfile.TemporaryDirectory() as folder:
        backup = Path(folder) / name
        shutil.copy(SAMPLE, backup)
        for language in ("zh-CN", "en"):
            sys.argv = ["app.py", "--backup", str(backup), "--data-dir", folder, "--offline", "--lang", language, *extra]
            at = AppTest.from_file(app.__file__, default_timeout=60)
            at.run()
            for page_hash, info in list(at._registered_pages.items()):
                at._page_hash = page_hash  # what a click on the sidebar's entry selects
                at.run()
                bodies = [element.proto.body for element in at.get("html")]
                seen_pages.append({"language": language, "page": info["url_pathname"] or "checkup", "exception": [str(e.value) for e in at.exception],
                                   "banners": [b for b in bodies if b.startswith("<div class=\"lm-banner-simulated\">")], "first": bodies[0] if bodies else "",
                                   "head": any("lm-page-head" in b for b in bodies)})
    return seen_pages


def crowd_on_page_three(until) -> list[dict]:
    """Page 3 with a made-up crowd cache up to ``until``, in both languages: the tag by the main light (and
    whether it shares a row with it), the list's columns and rows, the line under the chart around a trade."""
    from streamlit.testing.v1 import AppTest

    seen_pages = []
    with tempfile.TemporaryDirectory() as folder:
        stage(Path(folder), crowd_until=until)
        for language in ("zh-CN", "en"):
            STAGE["language"] = language
            at = AppTest.from_function(look_page, default_timeout=60)
            at.run()
            at.text_area(key=THOUGHT_KEY).input(NOTE)
            at.button[0].click().run()
            bodies = [element.proto.body for element in at.get("html")]
            tags = [b for b in bodies if b.startswith('<div class="lm-crowd-tag"')]
            columns = [c for c in at.get("column") if any(getattr(ch, "type", "") == "html" and ch.proto.body.startswith('<div class="lm-card lm-light-card"') for ch in c.children.values())]
            beside = bool(columns) and any(getattr(ch, "type", "") == "html" and ch.proto.body.startswith('<div class="lm-crowd-tag"')
                                           for column in at.get("column") for ch in column.children.values())
            frames = {frame.key.split("_")[1]: frame.value for frame in at.get("dataframe")}
            pick_row(at, "moments_trades_", 0)
            after = [element.proto.body for element in at.get("html")]
            seen_pages.append({
                "language": language, "calls": len(CALLS), "exception": [str(e.value) for e in at.exception], "tags": tags, "beside": beside,
                "columns": {name: list(frame.columns) for name, frame in frames.items()},
                "crowd": {name: list(frame["crowd"]) if "crowd" in frame else None for name, frame in frames.items()},
                "that_day": [b for b in after if "人群：" in b or "Crowd that day" in b],
            })
    return seen_pages


def crowd_on_page_two() -> list[dict]:
    """Page 2 with a made-up crowd cache: the card titles in page order."""
    import re

    from streamlit.testing.v1 import AppTest

    seen_pages = []
    with tempfile.TemporaryDirectory() as folder:
        stage(Path(folder), crowd_until=FIXED_NOW.date())
        for language in ("zh-CN", "en"):
            STAGE["language"] = language
            at = AppTest.from_function(mirror_page, default_timeout=60)
            at.run()
            bodies = [element.proto.body for element in at.get("html")]
            titles = [m.group(1) for b in bodies for m in [re.search(r'<p class="lm-card-title">([^<]*)</p>', b)] if m]
            seen_pages.append({"language": language, "exception": [str(e.value) for e in at.exception], "titles": titles})
    return seen_pages


def mirror_page():
    from ledger_mirror.ui import pages
    from tests.page_runs import STAGE

    pages.page_mirror(STAGE["data"], STAGE["language"])


SCENARIOS = {"keeps_the_look": keeps_the_look, "clicks_around": clicks_around}
APP_SCENARIOS = {
    "banner_simulated": lambda: banner_on_every_page("simulated-ledger-backup-v3.json"),
    "banner_sample": lambda: banner_on_every_page("sample_backup.json"),
    "banner_demo": lambda: banner_on_every_page("demo-ledger-backup-v3.json"),
    "banner_flag": lambda: banner_on_every_page("sample_backup.json", "--simulated"),
    "crowd_today": lambda: crowd_on_page_three(FIXED_NOW.date()),
    "crowd_earlier": lambda: crowd_on_page_three(FIXED_NOW.date().replace(day=1)),
    "crowd_page_two": crowd_on_page_two,
}


def main(argv: list[str]) -> int:
    from streamlit.testing.v1 import AppTest

    sys.modules["tests.page_runs"] = sys.modules[__name__]  # run as __main__: the page script must see this STAGE
    scripted_model()  # never the real model, whatever the scenario
    if argv[0] in APP_SCENARIOS:
        print(json.dumps(APP_SCENARIOS[argv[0]](), ensure_ascii=False))
        return 0
    with tempfile.TemporaryDirectory() as folder:
        stage(Path(folder))
        at = AppTest.from_function(look_page, default_timeout=60)
        at.run()
        print(json.dumps(SCENARIOS[argv[0]](at), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
