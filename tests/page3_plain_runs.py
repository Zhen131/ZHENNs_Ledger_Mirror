"""Page 3 said plainly (55B) and its horizon buttons (56B), driven by Streamlit's AppTest in a child process, for
``tests/test_page3_plain.py`` and ``tests/test_horizon_switch.py``.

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


# ---------------------------------------------------------------- 56B: the horizon buttons


def switch_seen(at, step: str) -> dict:
    """What page 3 shows after one step, and whether each horizon-bound piece is the picked view's, byte for byte."""
    import re

    from ledger_mirror.i18n import text
    from ledger_mirror.ui import components, kline
    from ledger_mirror.ui.state import RESULTS_KEY, SHOWN_KEY, picked_days

    language = page_runs.STAGE["language"]
    htmls = [html for _, html in bodies(at._tree)]
    shown = at.session_state[SHOWN_KEY]
    result = at.session_state[RESULTS_KEY][shown]
    days = picked_days(at.session_state, shown, result.light.days)
    view = result.views[days]
    switch = page_runs.widget(at, "button_group", "look_horizon_")
    frames = {frame.key.split("_")[1]: frame for frame in at.get("dataframe")}
    found = re.search(r'<script type="application/json" id="kline-data">(.*?)</script>', at.get("iframe")[0].proto.srcdoc, re.S)
    chart = json.loads(found.group(1))
    every = {m.id: m for m in view.moments.trades + (view.moments.journal or [])}
    return {
        "step": step, "calls": len(page_runs.CALLS), "exception": [str(e.value) for e in at.exception], "days": days, "default": result.light.days,
        "switch": {"value": switch.value, "options": [o.content for o in switch.proto.options], "label": switch.proto.label},
        "light": components.light_card(view.light, language) in htmls,
        "meta": re.search(r'<span class="lm-light-meta">([^<]*)</span>', next(h for h in htmls if h.startswith('<div class="lm-card lm-light-card">'))).group(1),
        "tables": components.trades_card(view.block, days, language) in htmls and components.journal_card(view.journal_block, days, language) in htmls,
        "marked": [re.findall(r'<tr class="lm-plain-on"><td class="lm-field">([^<]*)</td>', h) for h in htmls if "lm-plain-table" in h],
        "rows": [re.findall(r'<td class="lm-field">([^<]*)</td>', h) for h in htmls if "lm-plain-table" in h],
        "list_header": json.loads(frames["trades"].proto.columns)["score"]["label"] if frames["trades"].proto.columns else None,
        "outcomes_as_view": list(frames["trades"].value["outcome"]) == [text(language, f"moment.outcome.{m.outcome}") for m in view.moments.trades],
        "marks_as_view": all(mark["color"] == kline.colour_of(every[mark["id"].split("+")[0]].outcome) for mark in chart["marks"]),
        "mark_texts": [mark["text"] for mark in chart["marks"] if mark["text"]],
        "around": chart["intraday"],
        "paragraph_note": [h for h in htmls if h.startswith('<p class="lm-horizon-note">') and text(language, "horizon.limit") not in h],
        "limit_line": components.horizon_limit(language) in htmls,
    }


def switching() -> list[dict]:
    """One press; the five buttons; a row, then 90 days; English (its look made with a press) and back; a new sentence."""
    from streamlit.testing.v1 import AppTest

    page_runs.scripted_model()
    steps = []
    with tempfile.TemporaryDirectory() as folder:
        page_runs.stage(Path(folder))
        at = AppTest.from_function(page_runs.look_page, default_timeout=60)
        at.run()
        at.text_area(key=THOUGHT_KEY).input(NOTE)
        at.button[0].click().run()
        steps.append(switch_seen(at, "press"))
        for days in (7, 120, 90, 1, 30, 7, 7):
            page_runs.widget(at, "button_group", "look_horizon_").set_value(days).run()
            steps.append(switch_seen(at, f"days_{days}"))
        page_runs.pick_row(at, "moments_trades_", 0)
        steps.append(switch_seen(at, "row"))
        page_runs.widget(at, "button_group", "look_horizon_").set_value(90).run()
        steps.append(switch_seen(at, "row_90"))
        page_runs.STAGE["language"] = "en"
        at.run()
        steps.append({"step": "english_not_made_yet", "calls": len(page_runs.CALLS), "light": any("lm-light-card" in h for _, h in bodies(at._tree))})
        at.button[0].click().run()
        steps.append(switch_seen(at, "english"))
        page_runs.STAGE["language"] = "zh-CN"
        at.run()
        steps.append(switch_seen(at, "back_to_chinese"))
        at.text_area(key=THOUGHT_KEY).input(NOTE + "再看看。")
        at.button[0].click().run()
        steps.append(switch_seen(at, "new_sentence"))
    return steps


if __name__ == "__main__":
    print(json.dumps(switching() if sys.argv[1] == "switching" else shown(sys.argv[1]), ensure_ascii=False))
