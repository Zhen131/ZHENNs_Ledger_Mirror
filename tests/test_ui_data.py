"""The demo pages' data layer, on the fictional sample with the linear fake
candles. Offline, no model, no Streamlit: nothing here imports streamlit."""

from __future__ import annotations

import json
import re
import sys

import pytest

from ledger_mirror.agents.client import LocalModel
from ledger_mirror.agents.summarizer import DISCLAIMER, violates
from ledger_mirror.checkup import checkup_report
from ledger_mirror.mirror import spoken
from ledger_mirror.schema import ALL_FIELDS, NoteFields
from ledger_mirror.ui.data import (
    FORBIDDEN_COLUMN_WORDS,
    STATUS_NONE,
    STATUS_OK,
    STATUS_SMALL,
    LookError,
    LookResult,
    checkup_cards,
    checkup_details,
    headline_counts,
    load_demo,
    mirror_rows,
    prepare_table,
    quadrant_frame,
    run_look,
)
from tests.conftest import SAMPLE, utc

NOTE = "又涨了，怕错过，追一点。"  # a sentence from samples/sample_backup.json (fictional)
SCORE_TEXT = re.compile(r"^[+-]\d+\.\d%$|^not yet$")


def write_fields(path, sample_backup):
    """A notes_fields.jsonl for the first trades with words: three positive × activated, one negative × calm."""
    noted = [trade.id for trade in sample_backup.trades if trade.has_words]
    labels = [("positive", "activated")] * 3 + [("negative", "calm")]
    with path.open("w", encoding="utf-8") as handle:
        for trade_id, (valence, arousal) in zip(noted, labels):
            fields = NoteFields.model_validate({"valence": valence, "arousal": arousal, "intent": "buy"})
            handle.write(json.dumps({"trade_id": trade_id, "fields": fields.model_dump()}, ensure_ascii=False) + "\n")
    return noted[: len(labels)]


@pytest.fixture
def demo(tmp_path, sample_backup, fake_store):
    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    return load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=utc(2026, 9, 19))


def test_streamlit_is_not_imported_by_the_data_layer():
    assert "streamlit" not in sys.modules


def test_load_demo_reads_once_and_carries_the_six_indicators(demo):
    assert set(demo.indicators) == {"A1", "A2", "A3", "A4", "A5", "A6"}
    assert len(demo.trades) == 51 and len(demo.table) == 51  # the sample has no non-decision trade
    assert demo.fields_note is None and demo.offline_note is None
    assert len(demo.notes) == 43 and all(entry["source"] == "at_the_time" for entry in demo.notes.values())


def test_headline_counts_add_up(demo):
    counts = headline_counts(demo)
    assert counts["with_words"] + counts["silent"] == counts["decision_trades"] == len(demo.table)
    assert counts["with_words"] == len(spoken(demo.table)) == 43
    assert counts["months"] == demo.indicators["A2"].n
    assert counts["due_30d_with_words"] <= counts["with_words"] and counts["due_30d_silent"] <= counts["silent"]


def test_checkup_cards_are_six_with_three_statuses_and_the_report_numbers(demo):
    cards = checkup_cards(demo.indicators)
    assert [c["key"] for c in cards] == ["A1", "A2", "A3", "A4", "A5", "A6"]
    assert {c["status"] for c in cards} <= {STATUS_OK, STATUS_SMALL, STATUS_NONE}
    report = checkup_report(demo.indicators)
    a1, a2, a3, a4, a5, a6 = cards
    assert f"A1 disposition effect: {a1['reading']}  (PGR" in report
    assert f"Barber-Odean definition {a2['reading']}  n={a2['n']} months" in report
    assert f"A3 chasing: {a3['reading']} of decision buys" in report and a3["n"] == demo.indicators["A3"].n
    assert f"vs baseline {a5['subline'].split(' · ')[0].removeprefix('baseline ')}  n={a5['n']} sells" in report
    assert a6["reading"].count("(n=") == 2 and a4["reading"].count("(n=") == 2
    for card in cards:
        assert set(card) >= {"key", "name", "reading", "subline", "n", "reference", "status"}
        assert card["reference"]


def test_card_names_come_from_the_table_and_equal_the_indicator_names(demo):
    """The six names on the cards are the table's; on the sample they equal what checkup.py calls the indicators."""
    from ledger_mirror.i18n import text

    for card in checkup_cards(demo.indicators):
        assert card["name"] == text("en", f"indicator.{card['key']}.name") == demo.indicators[card["key"]].name


def test_status_follows_the_indicator_not_the_verdict(demo):
    """A4 with both sides under five is not computable; A1 with few sale days is a small sample."""
    cards = {c["key"]: c for c in checkup_cards(demo.indicators)}
    a4 = demo.indicators["A4"]
    if a4.value["after_loss"] is None and a4.value["after_gain"] is None:
        assert cards["A4"]["status"] == STATUS_NONE and "not enough" in cards["A4"]["reading"]
    a1 = demo.indicators["A1"]
    assert cards["A1"]["status"] == (STATUS_SMALL if "small sample" in a1.note else STATUS_OK)


def test_checkup_details_have_months_liquidation_and_the_four_counts(demo):
    details = checkup_details(demo.indicators)
    assert len(details["a2_months"]) == demo.indicators["A2"].n
    assert set(details["a2_months"][0]) == {"month", "turnover_barber_odean", "turnover_month_end", "unfinished"}
    assert set(details["a6_liquidation"]) == {"after_gain", "after_loss", "n_gain", "n_loss"}
    assert set(details["a1_counts"]) == {"realized_gains", "paper_gains", "realized_losses", "paper_losses"}


def test_mirror_rows_have_no_forbidden_column_and_one_row_per_trade_with_words(demo):
    rows = mirror_rows(demo.table, demo.notes)
    assert len(rows) == len(spoken(demo.table)) == 43
    assert not any(word in column for column in rows.columns for word in FORBIDDEN_COLUMN_WORDS)
    assert list(rows["date"]) == sorted(rows["date"], reverse=True)  # newest first (57B S-2; oldest first until then)
    assert set(rows["side"]) <= {"Buy", "Sell"} and set(rows["source"]) == {"at the time"}
    assert (rows["what_you_wrote"] != "").all()
    for n in (7, 30, 90):
        assert rows[f"score_{n}d_text"].map(lambda t: bool(SCORE_TEXT.match(t))).all()
        due = rows[f"score_{n}d"].notna()
        assert (rows.loc[due, f"score_{n}d_text"] != "not yet").all() and (rows.loc[~due, f"score_{n}d_text"] == "not yet").all()
    eight = mirror_rows(demo.table, demo.notes, all_fields=True)
    assert set(eight.columns) - set(rows.columns) == {"expectation", "horizon", "certainty", "self_control"}
    assert set(ALL_FIELDS) <= set(eight.columns)
    # the machine values next to the labels: the pills and the guards read these, never the words
    assert set(rows["type"]) <= {"buy", "sell"} and set(rows["source_key"]) == {"at_the_time"}
    assert ((rows["type"] == "buy") == (rows["side"] == "Buy")).all()


def test_quadrant_frame_has_four_rows_and_hollow_means_under_three(demo):
    frame = quadrant_frame(demo.table)
    assert len(frame) == 4 and list(frame.columns) == ["label", "valence", "arousal", "n", "mean_score", "hollow"]
    assert (frame["hollow"] == (frame["n"] < 3)).all()
    by_label = frame.set_index("label")
    assert by_label.loc["positive · activated", "n"] == 3 and not by_label.loc["positive · activated", "hollow"]
    assert by_label.loc["negative · calm", "n"] == 1 and by_label.loc["negative · calm", "hollow"]
    assert frame.attrs["excluded"] == 43 - 4


def test_prepare_table_notes_missing_fields(sample_trades, fake_store, tmp_path):
    from ledger_mirror.outcomes import ensure_candles
    from ledger_mirror.backup import load_backup

    markets = ensure_candles(load_backup(SAMPLE), sample_trades, fake_store)
    bundle = prepare_table(sample_trades, fake_store, markets, fields_path=tmp_path / "none.jsonl", notes_path=None)
    assert bundle.fields_note.startswith("note: no extracted fields at") and bundle.fields_by_id == {}
    assert len(bundle.table) == 51 and (bundle.table["valence"] == "silent").all()


def test_run_look_turns_a_missing_ollama_into_an_error_value(demo, monkeypatch):
    def down(self, *args, **kwargs):
        raise ConnectionError("Failed to connect to Ollama")

    monkeypatch.setattr(LocalModel, "chat_json", down)
    result = run_look(NOTE, demo.table)
    assert isinstance(result, LookError)
    assert result.message == "Ollama is not running on this machine. Start it with ollama serve and try again."
    assert isinstance(run_look("   ", demo.table), LookError)


def test_run_look_returns_fields_facts_and_a_paragraph_without_advice(demo, monkeypatch):
    answers = {
        "extractor": {
            "valence": "positive",
            "arousal": "activated",
            "expectation": "unstated",
            "intent": "buy",
            "reason": "gut",
            "horizon": "unstated",
            "assets_mentioned": [],
            "summary_en": "It rose again; afraid of missing out, I am buying a little.",
            "evidence": [
                {"field": "valence", "quote": "怕错过"},
                {"field": "arousal", "quote": "追一点"},
                {"field": "intent", "quote": "追一点"},
                {"field": "reason", "quote": "怕错过"},
            ],
        },
        "checker": {"supported": True, "reason": "fine"},
    }
    monkeypatch.setattr(LocalModel, "chat_json", lambda self, agent, system, user, schema, temperature, seed=7: answers[agent])
    monkeypatch.setattr(
        LocalModel,
        "chat_text",
        lambda self, agent, system, user, temperature, seed=7: "You have been here before, judging by what you wrote. Some of those moments turned out right.",
    )
    result = run_look(NOTE, demo.table)
    assert isinstance(result, LookResult)
    assert [row["field"] for row in result.field_rows] == list(ALL_FIELDS)
    by_field = {row["field"]: row for row in result.field_rows}
    assert by_field["valence"] == {"field": "valence", "value": "positive", "evidence": "怕错过"}
    assert by_field["horizon"]["value"] == "unstated" and by_field["horizon"]["evidence"] == ""
    assert result.fact_lines and result.fact_lines[0].startswith("What you wrote just now, in fields:")
    assert result.matched == 3  # the three positive × activated rows written by the fixture
    # the paragraph carries no advice word; the disclaimer is the fixed sentence (its own word "advice" is the point)
    assert violates(result.paragraph) == []
    assert result.disclaimer == DISCLAIMER and not result.paragraph.endswith(DISCLAIMER)
    assert violates(result.disclaimer) == ["advice"]
    assert result.source == "model" and result.seconds >= 0


def test_theme_css_keeps_the_ledger_palette_and_the_card_class():
    from ledger_mirror.ui import theme

    assert "#f7f3eb" in theme.CSS and "#df8f32" in theme.CSS and ".lm-card" in theme.CSS
    for name in (".lm-table td.lm-pos", ".lm-table td.lm-neg", ".lm-table td.lm-muted"):
        assert name in theme.CSS  # score colours must outrank the table's default ink colour (04D P1)
    for name in ("header[data-testid=\"stHeader\"]", "#MainMenu", "footer"):
        assert name in theme.CSS  # Streamlit's own chrome stays hidden
    assert "st-key-lang_switch" in theme.CSS and 'button[aria-checked="true"]' in theme.CSS  # the language switch is styled
    palette = {
        "#f7f3eb", "#fffdf8", "#ffffff", "#fbf7ef", "#eadfcd", "#d9c6aa", "#2d251d", "#786b5d", "#df8f32",
        "#b96516", "#fff0d6", "#3f7454", "#9a641e", "#a54135", "#b96a19", "#e8f2ec",
    }
    used = {m.lower() for m in re.findall(r"#[0-9a-fA-F]{6}\b", theme.CSS)}
    assert used <= palette  # no invented colour
    assert theme.STREAMLIT_THEME["theme.primaryColor"] == "#df8f32" and theme.STREAMLIT_THEME["browser.gatherUsageStats"] == "false"


def test_components_render_every_row_and_no_amount(demo):
    from ledger_mirror.ui import components

    rows = mirror_rows(demo.table, demo.notes)
    html = components.mirror_table_html(rows)
    assert html.count("<tr>") == len(rows) + 1  # one header row
    assert "lm-pill-buy" in html and "lm-pill-sell" in html and "at the time" in html
    assert not any(word in html.lower() for word in ("quantity", "total_value", "amount", "usdt"))
    eight = components.mirror_table_html(mirror_rows(demo.table, demo.notes, all_fields=True), all_fields=True)
    assert eight.count("<th>") == html.count("<th>") + 4
    grid = components.indicator_grid(checkup_cards(demo.indicators))
    assert grid.count("lm-eyebrow") == 6 and "lm-dot-" in grid
    assert "Nothing leaves this machine" in components.page_head("Mirror")
    assert components.facts_html(["<b>not html</b>"]).count("&lt;b&gt;") == 1  # ledger text is escaped
    assert "<script" not in html + grid


def test_ui_paths_come_from_the_demo_dir_and_missing_files_are_named(tmp_path):
    from ledger_mirror.cli import UiPathError, build_parser, build_ui_command, resolve_ui_paths

    demo = tmp_path / "demo"
    demo.mkdir()
    for name in ("x-backup-v3.json", "notes_sources_demo.json", "excluded_trade_ids_demo.json", "notes_fields.jsonl"):
        (demo / name).write_text("{}", encoding="utf-8")
    parse = build_parser().parse_args
    paths = resolve_ui_paths(parse(["ui", "--demo-dir", str(demo)]), tmp_path)
    assert paths["backup"] == demo / "x-backup-v3.json" and paths["fields"] == demo / "notes_fields.jsonl"
    assert paths["notes"] == demo / "notes_sources_demo.json" and paths["exclude"] == demo / "excluded_trade_ids_demo.json"
    other = tmp_path / "other.jsonl"
    other.write_text("", encoding="utf-8")
    assert resolve_ui_paths(parse(["ui", "--demo-dir", str(demo), "--fields", str(other)]), tmp_path)["fields"] == other
    (demo / "notes_fields.jsonl").unlink()
    # 52B S-5 (A0-18) turned "an inferred side file must exist" into "used when present, skipped when not";
    # a file named on the command line that does not exist is still refused, and the error names it
    with pytest.raises(UiPathError, match="notes_fields.jsonl"):
        resolve_ui_paths(parse(["ui", "--demo-dir", str(demo), "--fields", str(demo / "notes_fields.jsonl")]), tmp_path)
    assert resolve_ui_paths(parse(["ui", "--demo-dir", str(demo)]), tmp_path)["fields"] is None
    (demo / "y-backup-v3.json").write_text("{}", encoding="utf-8")
    with pytest.raises(UiPathError, match="exactly one"):
        resolve_ui_paths(parse(["ui", "--demo-dir", str(demo), "--fields", str(other)]), tmp_path)
    with pytest.raises(UiPathError, match="give a backup file"):
        resolve_ui_paths(parse(["ui"]), tmp_path)
    plain = resolve_ui_paths(parse(["ui", str(SAMPLE)]), tmp_path)  # no fields file anywhere: the pages run without fields
    assert plain["backup"] == SAMPLE and plain["fields"] is None and plain["notes"] is None
    command = build_ui_command(paths, tmp_path, 8765, True, None)
    assert "streamlit" in command and "run" in command and command[command.index("--server.port") + 1] == "8765"
    assert command[command.index("--browser.gatherUsageStats") + 1] == "false"
    assert command[command.index("--server.address") + 1] == "localhost"
    assert command[-1] == "--offline" and command.index("--") < command.index("--backup")


def test_ui_lang_is_passed_through_and_unknown_codes_are_refused(tmp_path):
    from ledger_mirror.cli import build_parser, build_ui_command, resolve_ui_paths

    parse = build_parser().parse_args
    args = parse(["ui", str(SAMPLE), "--lang", "zh-CN"])
    paths = resolve_ui_paths(args, tmp_path)
    command = build_ui_command(paths, tmp_path, 8501, True, None, args.lang)
    assert command[command.index("--lang") + 1] == "zh-CN" and command.index("--") < command.index("--lang")
    default = build_ui_command(paths, tmp_path, 8501, True, None, parse(["ui", str(SAMPLE)]).lang)
    assert default[default.index("--lang") + 1] == "en"  # the default language is English
    with pytest.raises(SystemExit):  # argparse refuses a language that is not listed
        parse(["ui", str(SAMPLE), "--lang", "hu"])


def test_ui_refuses_to_point_real_side_files_at_the_repository(tmp_path, capsys):
    from ledger_mirror.cli import main

    demo = tmp_path / "demo"
    demo.mkdir()
    for name in ("real-backup-v3.json", "notes_sources_demo.json", "excluded_trade_ids_demo.json", "notes_fields.jsonl"):
        (demo / name).write_text("{}", encoding="utf-8")
    assert main(["ui", "--demo-dir", str(demo)]) == 2  # default --data-dir data/ lies inside the repository
    assert "refusing to run" in capsys.readouterr().err


def test_chinese_variants_translate_the_words_and_keep_the_numbers(demo):
    """The same functions in zh-CN: names, sides, sources and labels in Chinese; the machine values untouched."""
    from ledger_mirror.ui import components

    names = [c["name"] for c in checkup_cards(demo.indicators, "zh-CN")]
    assert names == ["处置效应", "月换手率", "追高", "亏了之后加码", "排名效应", "回购效应"]
    english = checkup_cards(demo.indicators)
    for en, zh in zip(english, checkup_cards(demo.indicators, "zh-CN")):
        assert (en["key"], en["n"], en["status"], en["reference"]) == (zh["key"], zh["n"], zh["status"], zh["reference"])
        assert re.findall(r"[+-]?\d+(?:\.\d+)?%?", en["reading"] + en["subline"]) == re.findall(r"[+-]?\d+(?:\.\d+)?%?", zh["reading"] + zh["subline"])
    rows = mirror_rows(demo.table, demo.notes, language="zh-CN")
    assert set(rows["side"]) <= {"买入", "卖出"} and set(rows["source"]) == {"当时写的"}
    assert set(rows["type"]) <= {"buy", "sell"} and set(rows["source_key"]) == {"at_the_time"}
    assert rows["score_30d_text"].map(lambda t: bool(re.match(r"^[+-]\d+\.\d%$|^未到期$", t))).all()
    assert (rows["valence"] == mirror_rows(demo.table, demo.notes)["valence"]).all()  # the field columns stay machine values
    frame = quadrant_frame(demo.table, language="zh-CN")
    assert list(frame["label"]) == ["正面 · 平静", "正面 · 激动", "负面 · 平静", "负面 · 激动"]
    assert list(frame["n"]) == list(quadrant_frame(demo.table)["n"])
    html = components.mirror_table_html(rows, language="zh-CN")
    assert "买入" in html and "lm-pill-buy" in html and "<th>日期</th>" in html and "7 天" in html
    assert "Buy" not in html and "not yet" not in html
