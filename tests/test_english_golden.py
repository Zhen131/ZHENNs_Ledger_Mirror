"""The golden snapshot: every English sentence the demo pages render on the
fictional sample, byte for byte, as of ``main@73022f7``.

The i18n batch (W17-05) moves every sentence into a table. This test is the
proof that the move changed nothing: it renders the same components with the
same fixture as ``test_ui_data.py`` and compares the result with the file
committed before any string moved. The file is generated once
(``UPDATE_GOLDEN=1 pytest tests/test_english_golden.py``) and never updated.

No Streamlit here: the sentences that live in ``pages.py`` (which imports
streamlit) are copied into this test verbatim.
"""

from __future__ import annotations

import difflib
import json
import os
import re
from pathlib import Path

import pytest

from ledger_mirror.agents.summarizer import DISCLAIMER
from ledger_mirror.look import build_facts, template_summary
from ledger_mirror.schema import NoteFields
from ledger_mirror.ui import charts, components
from ledger_mirror.ui.data import (
    OLLAMA_DOWN,
    checkup_cards,
    checkup_details,
    field_rows,
    headline_counts,
    load_demo,
    mirror_rows,
    quadrant_frame,
    run_look,
)
from tests.conftest import SAMPLE, utc
from tests.test_ui_data import write_fields

GOLDEN = Path(__file__).resolve().parent / "golden" / "ui_english_73022f7.txt"


@pytest.fixture
def demo(tmp_path, sample_backup, fake_store):
    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    return load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=utc(2026, 9, 19))


def chart_titles(chart) -> list[str]:
    """Every axis and tooltip title in the chart's Vega-Lite spec, sorted, deduplicated."""
    return sorted(set(re.findall(r'"title": "([^"]*)"', json.dumps(chart.to_dict()))))


def render_english(demo) -> str:
    """Every sentence the three pages show, in a fixed order, one ``### name`` heading per piece."""
    counts = headline_counts(demo)
    details = checkup_details(demo.indicators)
    with_words = int((demo.table["source"] != "silent").sum())
    frame = quadrant_frame(demo.table)
    parts: list[tuple[str, str]] = []

    # 1. sidebar
    parts.append(("sidebar_head", components.sidebar_head()))
    parts.append(("sidebar_foot", components.sidebar_foot(len(demo.table), with_words)))

    # 2. the three page heads
    parts.append(("page_head.checkup", components.page_head("Check-up")))
    parts.append(("page_head.mirror", components.page_head("Mirror")))
    parts.append(("page_head.look", components.page_head("Look before you leap")))

    # 3. page 1: the three metric cards on top (the tuples as pages.page_checkup wrote them)
    parts.append(
        (
            "checkup.headline",
            components.metric_grid(
                [
                    ("Decision trades", counts["decision_trades"], "trades that were your own decisions"),
                    ("Trades with words", counts["with_words"], "carry a sentence you wrote"),
                    ("Months covered", counts["months"], "first trade to the latest one"),
                ]
            ),
        )
    )

    # 4. page 1: the six cards, the Details card
    parts.append(("checkup.indicator_grid", components.indicator_grid(checkup_cards(demo.indicators))))
    parts.append(("checkup.details_side", components.details_side(details)))
    parts.append(
        (
            "checkup.details_head",
            components.card_head("Details", "Monthly turnover month by month (Barber & Odean definition, the orange line), A6 in the liquidation definition, and the four counts behind A1."),
        )
    )

    # 5. page 2: the three metric cards on top, the two card heads, the toggle
    parts.append(
        (
            "mirror.headline",
            components.metric_grid(
                [
                    ("With words", counts["with_words"], "decision trades with a sentence of yours"),
                    ("Silent", counts["silent"], "decision trades without one"),
                    (
                        "Mean 30-day score, with words vs silent",
                        f"{components.percent(counts['mean_30d_with_words'])} · {components.percent(counts['mean_30d_silent'])}",
                        f"over {counts['due_30d_with_words']} and {counts['due_30d_silent']} trades whose 30 days have passed",
                    ),
                ]
            ),
        )
    )
    parts.append(
        (
            "mirror.table_head",
            components.card_head(
                "What you said, what you did, what happened next",
                "Every decision trade that carries your own words, oldest first. A score is the price move 7, 30 and 90 days later, positive when the decision turned out right.",
            ),
        )
    )
    parts.append(("mirror.toggle", "Show all eight fields"))
    parts.append(
        (
            "mirror.quadrants_head",
            components.card_head(
                "How you felt vs what happened",
                f"Mean 30-day score by how you felt when you wrote; hollow = fewer than 3 trades. Not shown: {frame.attrs.get('excluded', 0)} trades with words whose feeling was neutral or unstated.",
            ),
        )
    )

    # 6. page 2: the table, four and eight fields; the four quadrant labels
    parts.append(("mirror.table", components.mirror_table_html(mirror_rows(demo.table, demo.notes))))
    parts.append(("mirror.table.all_fields", components.mirror_table_html(mirror_rows(demo.table, demo.notes, all_fields=True), all_fields=True)))
    parts.append(("mirror.quadrant_labels", "\n".join(frame["label"])))

    # 7. page 3: the input card, the button, the hint, the spinner, the two result cards, the fields table, the accent card
    parts.append(("look.input_head", components.card_head("What are you thinking right now?", "Write it the way you would write it in the ledger. Nothing you type is saved.")))
    parts.append(("look.text_area_label", "What are you thinking right now?"))
    parts.append(("look.button", "Look"))
    parts.append(("look.hint", "about 30–60 seconds on this machine"))
    parts.append(("look.spinner", "Reading your words, then your records…"))
    parts.append(("look.fields_head", components.card_head("In fields", "What your sentence states, field by field; a field the sentence does not state stays unstated.")))
    parts.append(("look.facts_head", components.card_head("Facts from your records", "Counted from the trades that match the stated fields. Fewer than three matches give dates only.")))
    parts.append(("look.field_rows", components.field_rows_html(field_rows(NoteFields.model_validate({"valence": "positive", "intent": "buy"})))))
    parts.append(("look.accent_card", components.accent_card("p", DISCLAIMER, "Written by model · 42 s")))

    # 8. the fact sheet and the template in the three cases: three or more matches, one match, none
    for name, stated in (("many", {"valence": "positive"}), ("one", {"valence": "negative", "arousal": "calm"}), ("none", {"valence": "neutral"})):
        facts = build_facts(NoteFields.model_validate(stated), demo.table)
        parts.append((f"facts.{name}", facts.sheet()))
        parts.append((f"template.{name}", template_summary(facts)))

    # 9. the two error sentences
    parts.append(("look.error.empty", run_look("   ", demo.table).message))
    parts.append(("look.error.ollama_down", OLLAMA_DOWN))

    # 10. the words in the two charts: axis titles and tooltip titles
    parts.append(("chart.turnover", "\n".join(chart_titles(charts.turnover_line(details["a2_months"])))))
    parts.append(("chart.quadrants", "\n".join(chart_titles(charts.quadrant_bars(frame)))))

    # 11. app.py: the three navigation titles and the loading sentence (copied verbatim; app.py imports streamlit)
    parts.append(("nav", "Check-up\nMirror\nLook before you leap"))
    parts.append(("app.loading", "Reading the ledger…"))

    return "".join(f"### {name}\n{body}\n" for name, body in parts)


def test_english_rendering_is_byte_identical_to_the_golden_snapshot(demo):
    rendered = render_english(demo)
    if os.environ.get("UPDATE_GOLDEN") == "1":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(rendered, encoding="utf-8")
    golden = GOLDEN.read_text(encoding="utf-8")
    if rendered != golden:
        diff = "\n".join(difflib.unified_diff(golden.splitlines(), rendered.splitlines(), "golden", "rendered", lineterm=""))
        print(diff)
    assert rendered == golden, "the English rendering differs from tests/golden/ui_english_73022f7.txt (diff printed above)"
