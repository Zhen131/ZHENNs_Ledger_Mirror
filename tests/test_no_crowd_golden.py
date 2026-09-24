"""54B P-3: with no crowd cache, pages 2 and 3 and the ``look`` command are byte for byte what they were
when batch 53 ended. ``tests/page_snapshots.py`` writes everything the pages show (every HTML block, the
chart's document by SHA-256, every table, button group, tab, expander and chart spec) and ``look``'s
output; ``tests/golden/no_crowd_7774891.txt`` is that text as the code of ``7774891`` wrote it (unpacked
with ``git archive``, first on ``PYTHONPATH``), once, never updated. Streamlit runs in a child process.

55B 〇-6 (57B the same): the snapshot is compared section by section (``### name``). A section a later batch
changed on purpose is listed in that batch's ``CHANGED_ON_PURPOSE_*`` with the reason, and is pinned by a test
of its own below; every other section is still the golden file's, byte for byte. Merged in 56B 〇-5: 55's way of
comparing, the three batches' constants, every batch's pinned tests."""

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
CHANGED_ON_PURPOSE_56 = (
    "page3.zh-CN.overview",  # 56: the five horizon buttons and the grey line under the light; the rest follows the picked horizon (30 here)
    "page3.zh-CN.first_trade",  # the same page after a trade row is picked
    "page3.zh-CN.first_diary_entry",  # the same page after a diary row is picked
    "page3.en.overview",  # the same three in English
    "page3.en.first_trade",
    "page3.en.first_diary_entry",
)
# 57B: page 2 in both languages. Pinned by the tests at the end of this file and by tests/test_plain_pages.py.
CHANGED_ON_PURPOSE_57 = {
    "page2.zh-CN": "page 2 reordered: the mood chart before the table (S-1); the table newest first, 20 to a page (S-2); plain words (S-3)",
    "page2.en": "the same page in English, changed with it (57B 〇-8)",
}
# 55B 第五节 (the 9-24 patch): the scripted model's paragraph loses its "3" — the model may write no number (S-8).
CHANGED_ON_PURPOSE_55P = (
    "cli.look.diary",  # S-8: `look` prints the scripted paragraph, now without its number
    "page3.zh-CN.overview",  # S-8: the model's paragraph on page 3, the same sentence without its number; S-10: the light's ⓘ is pages 1 and 2's
    "page3.zh-CN.first_trade",
    "page3.zh-CN.first_diary_entry",
    "page3.en.overview",
    "page3.en.first_trade",
    "page3.en.first_diary_entry",
    "page2.zh-CN",  # S-11: page 2's three counts labelled in plain words, the three numbers unchanged
    "page2.en",
)
CHANGED_ON_PURPOSE = (*CHANGED_ON_PURPOSE_55, *CHANGED_ON_PURPOSE_56, *CHANGED_ON_PURPOSE_57, *CHANGED_ON_PURPOSE_55P)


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
    assert "".join(f"### {name}{body}" for name, body in then.items()) == golden  # the split loses nothing (57B)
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
def test_55_page_three_keeps_53s_chart_list_and_old_cards_and_adds_the_plain_pieces_in_order(rendered, name):
    from ledger_mirror.i18n import text

    language = name.split(".")[1]
    t = lambda key, **values: text(language, key, **values)  # noqa: E731
    now, then = elements(sections(rendered)[name]), elements(sections(GOLDEN.read_text(encoding="utf-8"))[name])

    # the K-line chart and the list: byte for byte 53's, from the chart's card head to the list's last table
    def chart_and_list(items):
        first = index_of(items, f'<p class="lm-card-title">{t("kline.title")}</p>')
        last = max(i for i, (_, kind, _) in enumerate(items) if kind == "dataframe")
        return "".join(text_ for _, _, text_ in items[first:last + 1])

    assert chart_and_list(now) == chart_and_list(then)

    # top to bottom: what it was read as, the light, the chart, the small tables, the model's title and paragraph, the raw records
    order = [
        index_of(now, '<div class="lm-read">'),
        index_of(now, '<div class="lm-card lm-light-card">'),
        index_of(now, t("kline.title")),
        index_of(now, t("plain.trades.title")),
        index_of(now, f'<p class="lm-card-title">{t("journal.title")}</p>'),  # the new diary card; the old one is in the fold, further down
        index_of(now, t("plain.model.title")),
        index_of(now, "lm-accent-card"),
        index_of(now, f"expander: {t('plain.raw.title')} expanded False"),
    ]
    assert order == sorted(order) and order[-2] == order[-3] + 1

    # the light's card holds 53's badge, then the ⓘ and the program's sentence
    old_light = body(then[index_of(then, '<div class="lm-card lm-light-card">')])
    new_light = body(now[order[1]])
    assert old_light.endswith("</div></div>") and new_light.startswith(old_light[: -len("</div>")])
    assert 'class="lm-info lm-info-title" tabindex="0"' in new_light and f'<p class="lm-conclusion">{t("plain.too_few.buy", days=30, due=3)}</p>' in new_light  # the ⓘ: pages 1 and 2's since 第五节 S-10

    # the model's paragraph is 53's accent card, byte for byte, right under its title — with the scripted draft that
    # carries no number since the 9-24 patch (55B 第五节 S-8)
    from tests.test_no_journal_golden import DRAFTS, OLD_CLEAN

    assert body(now[order[6]]) == body(then[index_of(then, "lm-accent-card")]).replace(OLD_CLEAN, DRAFTS["clean"][0])

    # the three old cards — the fields, the facts, the diary's — are 53's byte for byte, inside the folded raw records
    fold_indent = now[order[7]][0]
    folded = [body(item) for item in now[order[7] + 1:] if item[1] == "html" and item[0] > fold_indent]
    old_cards = [body(then[index_of(then, f'<p class="lm-card-title">{t(f"{area}.title")}</p>')]) for area in ("look.fields", "look.facts", "journal")]
    assert folded == old_cards
    assert "expander: " + t("look.fields.title") not in sections(rendered)[name]  # the old fold is gone; its card is in the new one


# ---------------------------------------------------------------- 56B: the horizon buttons in the six page-3 sections


@pytest.mark.parametrize("name", CHANGED_ON_PURPOSE_56)
def test_56_the_horizon_buttons_sit_right_under_the_light_at_the_sentences_own_horizon(rendered, name):
    from ledger_mirror.i18n import text

    language = name.split(".")[1]
    t = lambda key, **values: text(language, key, **values)  # noqa: E731
    section = sections(rendered)[name]
    now = elements(section)
    light = index_of(now, '<div class="lm-card lm-light-card">')
    options = [t("horizon.option_yours" if d == 30 else "horizon.option", days=d) for d in (1, 7, 30, 90, 120)]
    assert now[light + 1][1] == "button_group" and now[light + 1][2].strip() == f"button_group look_horizon_<look>: options {options} value 30"
    assert body(now[light + 2]) == f'<p class="lm-horizon-note">{t("horizon.limit")}</p>'
    assert f'<p class="lm-card-title">{t("kline.title")}</p>' in now[light + 3][2]  # then the chart, as before
    assert "上面这段话说的是" not in section and "The paragraph above speaks of" not in section  # the sentence's own horizon: no note


# ---------------------------------------------------------------- 57B: what the page-2 sections taken out now mean (57B 〇-7)


@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_without_a_crowd_cache_page_two_has_no_crowd_and_the_chart_before_the_table(rendered, language):
    from ledger_mirror.i18n import text

    page = sections(rendered)[f"page2.{language}"]
    assert "crowd" not in page.lower() and "人群" not in page  # no card, no dot, no word of the crowd
    titles = re.findall(r'<p class="lm-card-title">([^<]*)</p>', page)
    assert titles == [text(language, "mirror.quadrants.title"), text(language, "mirror.table.title")]
    assert page.index("lm-metric-label") < page.index(text(language, "mirror.quadrants.title")) < page.index("chart: ") < page.index(text(language, "mirror.table.title"))


# ---------------------------------------------------------------- 56B 〇-5: pages 2 and 3 as the merge of 55, 56 and 57 left them

PAGES_AFTER_55_57 = ROOT / "tests" / "golden" / "pages_after_55_57.txt"


def test_pages_two_and_three_are_what_the_merge_and_the_9_24_patch_left(rendered):
    """``tests/golden/pages_after_55_57.txt`` was written by ``python -m tests.page_snapshots`` on the merge commit
    (56B 〇-5), and written once more when the 9-24 patch (55B 第五节 S-13) was done; not again. It guards the batches
    after this one; it replaces none of the tests above."""
    after = PAGES_AFTER_55_57.read_text(encoding="utf-8")
    if rendered != after:
        print("\n".join(difflib.unified_diff(after.splitlines(), rendered.splitlines(), "pages_after_55_57", "now", lineterm="", n=1)))
    assert rendered == after


# ---------------------------------------------------------------- 55B 第五节 (the 9-24 patch): the sections it takes out


def test_55p_look_prints_the_scripted_paragraph_without_its_number(rendered):
    from tests.test_no_journal_golden import DRAFTS, OLD_CLEAN

    now, then = sections(rendered)["cli.look.diary"], sections(GOLDEN.read_text(encoding="utf-8"))["cli.look.diary"]
    assert then.count(OLD_CLEAN) == 1 and now == then.replace(OLD_CLEAN, DRAFTS["clean"][0])  # everything else as 53 left it
    assert "Mirror (model):\nYou have been here before, judging by what you wrote." in now


@pytest.mark.parametrize("language", ["zh-CN", "en"])
def test_55p_page_twos_counts_are_the_programs_under_plain_labels(rendered, language, tmp_path, sample_backup, fake_store):
    """55B 第五节 S-11: page 2's head is what the program renders from ``headline_counts`` on the same sample —
    the three numbers unchanged — under the six new labels; none of the six old ones is left."""
    from ledger_mirror.i18n import TABLES
    from ledger_mirror.ui import components
    from ledger_mirror.ui.data import headline_counts, load_demo
    from tests.conftest import SAMPLE, utc
    from tests.test_ui_data import write_fields

    before = {  # the six values the table held at the merge commit (8e6d957)
        "zh-CN": ["有话", "带着你一句话的决策交易", "沉默", "没有话的决策交易", "30 天平均成绩：有话 · 沉默", "分别按 {due_with_words} 笔和 {due_silent} 笔已满 30 天的交易算"],
        "en": ["With words", "decision trades with a sentence of yours", "Silent", "decision trades without one", "Mean 30-day score, with words vs silent",
               "over {due_with_words} and {due_silent} trades whose 30 days have passed"],
    }[language]
    keys = [f"mirror.headline.{name}" for name in ("with_words.label", "with_words.sub", "silent.label", "silent.sub", "mean.label", "mean.sub")]
    page = sections(rendered)[f"page2.{language}"]
    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    demo = load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=utc(2026, 9, 19))
    counts = headline_counts(demo)
    head = components.metric_grid(components.mirror_headline_items(counts, language))
    assert f"html: {head}" in page  # the head on the page is the program's, from the counts
    assert re.findall(r'<div class="lm-metric-value[^"]*">([^<]*)</div>', head) == [str(counts["with_words"]), str(counts["silent"]),
                                                                                 f"{components.percent(counts['mean_30d_with_words'])} · {components.percent(counts['mean_30d_silent'])}"]
    for key, old in zip(keys, before):
        new = TABLES[language][key].format(due_with_words=counts["due_30d_with_words"], due_silent=counts["due_30d_silent"]) if "{" in old else TABLES[language][key]
        old = old.format(due_with_words=counts["due_30d_with_words"], due_silent=counts["due_30d_silent"]) if "{" in old else old
        assert page.count(new) == 1 and old not in page.replace(new, ""), (new, old)  # the Chinese subline keeps its old half, after the score's explanation
