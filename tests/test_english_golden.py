"""The golden snapshot: every English sentence the demo pages render on the
fictional sample, byte for byte, as of ``main@73022f7``.

The i18n batch (W17-05) moves every sentence into a table. This test is the
proof that the move changed nothing: it renders the same components with the
same fixture as ``test_ui_data.py`` and compares the result with the file
committed before any string moved. The file is generated once
(``UPDATE_GOLDEN=1 pytest tests/test_english_golden.py``) and never updated.

The first version of this test (``git show 13d3542:tests/test_english_golden.py``)
copied the sentences that lived in ``pages.py`` verbatim; since the pages read
the table, the same pieces are rendered through the table's functions, in the
interface language ``render_pages`` is asked for. ``render_pages(demo, "zh-CN")``
is what the leak and number guards in ``test_i18n.py`` compare against.

No Streamlit here.
"""

from __future__ import annotations

from ledger_mirror.ui.data import table_page, trade_moments  # 57B S-2: the table newest first, a page at a time, as page 2 shows it
from ledger_mirror.ui.data import quadrant_names  # 57B S-3: the mood chart's four groups in plain words
import difflib
import json
import os
import re
from pathlib import Path

import pytest

from ledger_mirror.agents.summarizer import DISCLAIMER
from ledger_mirror.i18n import text
from ledger_mirror.look import build_facts, fact_lines, template_summary
from ledger_mirror.schema import NoteFields
from ledger_mirror.ui import charts, components
from ledger_mirror.ui.data import (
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

# Since 57B the golden file is compared ``### `` section by section: a section a batch changed on purpose is listed in
# that batch's ``CHANGED_ON_PURPOSE_<batch>`` with the reason, and a test of its own pins what it now means
# (``tests/test_plain_pages.py`` for 57); every section no batch lists is still byte for byte the golden file's.
# 57B 〇-8: only page 1's and page 2's sections (checkup.*, mirror.*, chart.*) may be listed here.
CHANGED_ON_PURPOSE_57 = {
    "mirror.table_head": "the subtitle says newest first, 20 to a page (S-2)",
    "mirror.table": "the same rows newest first, then the pager's words (S-2)",
    "mirror.table.all_fields": "the same rows with all eight fields, newest first (S-2)",
    "mirror.quadrants_head": "the mood chart's plain title and subtitle, the ⓘ with the literature's terms (S-3)",
    "mirror.quadrant_labels": "the four groups in plain words, as the chart's axis now names them (S-3)",
    "chart.quadrants": "the tooltip names the group in plain words too (S-3)",
    "checkup.headline": "the three counts on page 1 labelled in plain words (S-5)",
    "checkup.indicator_grid": "the six cards: a question, the academic name in small print, a plain reading, the literature behind the ⓘ (S-5)",
    "checkup.details_head": "the Details folded away, its fold titled for the expert; the subtitle inside, unchanged (S-5)",
}


@pytest.fixture
def demo(tmp_path, sample_backup, fake_store):
    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    return load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=utc(2026, 9, 19))


def chart_titles(chart) -> list[str]:
    """Every axis and tooltip title in the chart's Vega-Lite spec, sorted, deduplicated."""
    return sorted(set(re.findall(r'"title": "([^"]*)"', json.dumps(chart.to_dict(), ensure_ascii=False))))


def render_pages(demo, language: str) -> list[tuple[str, str]]:
    """Every sentence the three pages show, in a fixed order: (name, rendered piece)."""
    t = lambda key, **values: text(language, key, **values)  # noqa: E731
    counts = headline_counts(demo)
    details = checkup_details(demo.indicators)
    with_words = int((demo.table["source"] != "silent").sum())
    frame = quadrant_frame(demo.table, language=language)
    parts: list[tuple[str, str]] = []

    # 1. sidebar
    parts.append(("sidebar_head", components.sidebar_head(language)))
    parts.append(("sidebar_foot", components.sidebar_foot(len(demo.table), with_words, language)))

    # 2. the three page heads
    parts.append(("page_head.checkup", components.page_head(t("nav.checkup"), language)))
    parts.append(("page_head.mirror", components.page_head(t("nav.mirror"), language)))
    parts.append(("page_head.look", components.page_head(t("nav.look"), language)))

    # 3. page 1: the three metric cards on top
    parts.append(("checkup.headline", components.metric_grid(components.checkup_headline_items(counts, language))))

    # 4. page 1: the six cards, the Details card
    parts.append(("checkup.indicator_grid", components.indicator_grid(checkup_cards(demo.indicators, language), language)))
    parts.append(("checkup.details_side", components.details_side(details, language)))
    parts.append(("checkup.details_head", "\n".join([t("checkup.details.title"), components.details_note(language)])))

    # 5. page 2: the three metric cards on top, the two card heads, the toggle
    parts.append(("mirror.headline", components.metric_grid(components.mirror_headline_items(counts, language))))
    parts.append(("mirror.table_head", components.card_head_for("mirror.table", language)))
    parts.append(("mirror.toggle", t("mirror.toggle")))
    parts.append(("mirror.quadrants_head", components.quadrants_head(frame.attrs.get("excluded", 0), language)))

    # 6. page 2: the table, four and eight fields, newest first; every page of it, then the pager's words (57B S-2); the four quadrant labels
    moments = trade_moments(demo.trades)
    rows = mirror_rows(demo.table, demo.notes, language=language, moments=moments)
    pages = table_page(rows, 1)[2]
    pager = [t("mirror.pager.prev"), components.pager_where(1, pages, language), t("mirror.pager.next"), t("mirror.pager.jump"), t("mirror.pager.option", page=pages)]
    parts.append(("mirror.table", "\n".join([components.mirror_table_html(rows, language=language), *pager])))
    parts.append(("mirror.table.all_fields", components.mirror_table_html(mirror_rows(demo.table, demo.notes, all_fields=True, language=language, moments=moments), all_fields=True, language=language)))
    parts.append(("mirror.quadrant_labels", "\n".join(quadrant_names(frame, language))))

    # 7. page 3: the input card, the button, the hint, the spinner, the two result cards, the fields table, the accent card
    parts.append(("look.input_head", components.card_head_for("look.input", language)))
    parts.append(("look.text_area_label", t("look.input.title")))
    parts.append(("look.button", t("look.button")))
    parts.append(("look.hint", t("look.hint")))
    parts.append(("look.spinner", t("look.spinner")))
    parts.append(("look.fields_head", components.card_head_for("look.fields", language)))
    parts.append(("look.facts_head", components.card_head_for("look.facts", language)))
    parts.append(("look.field_rows", components.field_rows_html(field_rows(NoteFields.model_validate({"valence": "positive", "intent": "buy"})), language)))
    parts.append(("look.accent_card", components.accent_card("p", t("look.disclaimer"), components.look_byline("model", 42.0, language))))

    # 8. the fact sheet and the template in the three cases: three or more matches, one match, none
    # (in English the worded lines are the sheet itself; in another language they are what page 3 shows)
    for name, stated in (("many", {"valence": "positive"}), ("one", {"valence": "negative", "arousal": "calm"}), ("none", {"valence": "neutral"})):
        facts = build_facts(NoteFields.model_validate(stated), demo.table)
        parts.append((f"facts.{name}", "\n".join(fact_lines(facts, language))))
        parts.append((f"template.{name}", template_summary(facts, language)))

    # 9. the two error sentences
    parts.append(("look.error.empty", run_look("   ", demo.table, language=language).message))
    parts.append(("look.error.ollama_down", t("look.error.ollama_down")))

    # 10. the words in the two charts: axis titles and tooltip titles
    parts.append(("chart.turnover", "\n".join(chart_titles(charts.turnover_line(details["a2_months"], language)))))
    parts.append(("chart.quadrants", "\n".join(chart_titles(charts.quadrant_bars(frame, language)))))

    # 11. app.py: the three navigation titles and the loading sentence
    parts.append(("nav", "\n".join(t(f"nav.{page}") for page in ("checkup", "mirror", "look"))))
    parts.append(("app.loading", t("app.loading")))
    return parts


def render_english(demo) -> str:
    """The pieces in English, one ``### name`` heading each — the golden file's format."""
    return "".join(f"### {name}\n{body}\n" for name, body in render_pages(demo, "en"))


def sections(snapshot: str) -> dict[str, str]:
    """``### name`` heading → the section's body, in the file's order."""
    parts = re.split(r"^### (.+)\n", snapshot, flags=re.M)
    assert parts[0] == "", "a snapshot starts with its first heading"
    return dict(zip(parts[1::2], parts[2::2]))


# 55B 第五节 S-11 (the 9-24 patch): page 2's three counts labelled in plain words; the three numbers unchanged.
CHANGED_ON_PURPOSE_55P = {
    "mirror.headline": "page 2's three counts labelled in plain words, the score explained once (55B 第五节 S-11)",
}
# the page 2 labels as the golden file has them (the English table before S-11), new → old
MIRROR_HEADLINE_BEFORE = {
    "Trades you wrote about": "With words",
    "you left a sentence of your own on each": "decision trades with a sentence of yours",
    "Trades you did not write about": "Silent",
    "not a sentence of yours on these": "decision trades without one",
    "Mean score 30 days later: written · unwritten": "Mean 30-day score, with words vs silent",
    "score = how far the price moved in 30 days, counted positive when you were right; over 40 and 8 trades 30 days old":
        "over 40 and 8 trades whose 30 days have passed",
}


def changed_on_purpose() -> set[str]:
    """Every section any batch lists in its ``CHANGED_ON_PURPOSE_*``."""
    return {name for key, value in globals().items() if key.startswith("CHANGED_ON_PURPOSE_") for name in value}


def test_english_rendering_is_byte_identical_to_the_golden_snapshot(demo):
    rendered = render_english(demo)
    assert DISCLAIMER in rendered and DISCLAIMER == text("en", "look.disclaimer")
    if os.environ.get("UPDATE_GOLDEN") == "1":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(rendered, encoding="utf-8")
    golden = GOLDEN.read_text(encoding="utf-8")
    then, now = sections(golden), sections(rendered)
    assert "".join(f"### {name}\n{body}" for name, body in then.items()) == golden  # the split loses nothing
    assert list(now) == list(then)
    changed = changed_on_purpose()
    assert changed <= set(then), f"listed but not in the golden file: {changed - set(then)}"
    assert all(name.startswith(("checkup.", "mirror.", "chart.")) for name in CHANGED_ON_PURPOSE_57)  # 57B 〇-8: pages 1 and 2 only
    kept = [name for name in then if name not in changed]
    for name in kept:
        if now[name] != then[name]:
            print("\n".join(difflib.unified_diff(then[name].splitlines(), now[name].splitlines(), f"golden {name}", f"rendered {name}", lineterm="")))
    assert [name for name in kept if now[name] != then[name]] == [], "a section differs from tests/golden/ui_english_73022f7.txt (diff printed above)"


def test_55p_page_twos_counts_are_the_same_three_numbers_under_plain_labels(demo):
    """55B 第五节 S-11: with the six new label strings swapped back, the section is the golden one byte for byte."""
    golden = GOLDEN.read_text(encoding="utf-8").split("### mirror.headline\n", 1)[1].split("\n### ", 1)[0]
    now = dict(render_pages(demo, "en"))["mirror.headline"]
    before = now
    for new, old in MIRROR_HEADLINE_BEFORE.items():
        assert before.count(new) == 1, new
        before = before.replace(new, old)
    assert before == golden
    assert re.findall(r'<div class="lm-metric-value[^"]*">([^<]*)</div>', now) == re.findall(r'<div class="lm-metric-value[^"]*">([^<]*)</div>', golden)
