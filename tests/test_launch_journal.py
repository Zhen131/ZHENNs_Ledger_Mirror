"""Launch arguments for the diary (52B S-5): ``look`` and ``ui`` take --journal and --journal-fields;
--demo-dir uses the side files it has and skips the rest. Offline, scripted model, no Streamlit."""

from __future__ import annotations

import pytest

from ledger_mirror.cli import DEMO_SIDE_FILES, UiPathError, build_parser, build_ui_command, main, resolve_ui_paths
from tests.conftest import SAMPLE, utc, write_cached_candles
from tests.test_journal import JOURNAL, JOURNAL_FIELDS

parse = build_parser().parse_args


def demo_dir(tmp_path, *side_files: str):
    demo = tmp_path / "habits"
    demo.mkdir()
    (demo / "simulated-ledger-backup-v3.json").write_text("{}", encoding="utf-8")
    for name in side_files:
        (demo / name).write_text("", encoding="utf-8")
    return demo


# ---------------------------------------------------------------- P-7: --demo-dir without its side files still starts


def test_a_demo_dir_with_only_the_backup_starts_and_says_what_it_skipped(tmp_path, capsys):
    demo = demo_dir(tmp_path)
    paths = resolve_ui_paths(parse(["ui", "--demo-dir", str(demo)]), tmp_path / "data")
    assert paths["backup"] == demo / "simulated-ledger-backup-v3.json"
    assert all(paths[name] is None for name in DEMO_SIDE_FILES)
    out = capsys.readouterr().out.splitlines()
    assert out == [f"ui: no {file_name} in {demo}; going on without it" for file_name in DEMO_SIDE_FILES.values()]


def test_a_simulated_book_uses_its_fields_and_diary_and_skips_the_recall_files(tmp_path, capsys):
    demo = demo_dir(tmp_path, "notes_fields.jsonl", "journal.jsonl", "journal_fields.jsonl")
    paths = resolve_ui_paths(parse(["ui", "--demo-dir", str(demo)]), demo)
    assert (paths["fields"], paths["journal"], paths["journal_fields"]) == (demo / "notes_fields.jsonl", demo / "journal.jsonl", demo / "journal_fields.jsonl")
    assert paths["notes"] is None and paths["exclude"] is None
    assert capsys.readouterr().out.splitlines() == [
        f"ui: no notes_sources_demo.json in {demo}; going on without it",
        f"ui: no excluded_trade_ids_demo.json in {demo}; going on without it",
    ]
    command = build_ui_command(paths, demo, 8501, True, None)
    tail = command[command.index("--"):]
    assert tail[tail.index("--journal") + 1] == str(demo / "journal.jsonl") and tail[tail.index("--journal-fields") + 1] == str(demo / "journal_fields.jsonl")
    assert "--notes" not in tail and "--exclude" not in tail


def test_notes_fields_missing_from_the_demo_dir_falls_back_to_the_data_dir_quietly(tmp_path, capsys):
    demo = demo_dir(tmp_path, "journal.jsonl")
    data = tmp_path / "data"
    data.mkdir()
    (data / "notes_fields.jsonl").write_text("", encoding="utf-8")
    paths = resolve_ui_paths(parse(["ui", "--demo-dir", str(demo)]), data)
    assert paths["fields"] == data / "notes_fields.jsonl" and paths["journal"] == demo / "journal.jsonl"
    assert "notes_fields.jsonl" not in capsys.readouterr().out


# ---------------------------------------------------------------- P-7: a file named on the command line must exist


@pytest.mark.parametrize("flag", ["--journal", "--journal-fields", "--notes", "--exclude", "--fields"])
def test_a_named_file_that_does_not_exist_is_still_refused(tmp_path, flag):
    demo = demo_dir(tmp_path, *DEMO_SIDE_FILES.values())
    with pytest.raises(UiPathError, match=f"^{flag}: file not found: .*nowhere.jsonl$"):
        resolve_ui_paths(parse(["ui", "--demo-dir", str(demo), flag, str(tmp_path / "nowhere.jsonl")]), tmp_path)
    with pytest.raises(UiPathError, match="file not found"):
        resolve_ui_paths(parse(["ui", str(SAMPLE), flag, str(tmp_path / "nowhere.jsonl")]), tmp_path)


def test_named_files_override_the_demo_dir(tmp_path):
    demo = demo_dir(tmp_path, *DEMO_SIDE_FILES.values())
    paths = resolve_ui_paths(parse(["ui", "--demo-dir", str(demo), "--journal", str(JOURNAL), "--journal-fields", str(JOURNAL_FIELDS)]), tmp_path)
    assert paths["journal"] == JOURNAL and paths["journal_fields"] == JOURNAL_FIELDS and paths["fields"] == demo / "notes_fields.jsonl"


def test_ui_treats_a_diary_outside_the_repository_as_real(tmp_path, capsys):
    diary = tmp_path / "journal.jsonl"
    diary.write_text("", encoding="utf-8")
    assert main(["ui", str(SAMPLE), "--journal", str(diary)]) == 2  # default --data-dir data/ lies inside the repository
    assert "journal.jsonl lives outside the repository" in capsys.readouterr().err


# ---------------------------------------------------------------- look: the diary on the command line; the pages' data


def test_look_reads_the_diary_and_adds_its_block_and_light(tmp_path, sample_backup, monkeypatch, capsys):
    from tests.test_no_journal_golden import DRAFTS, FIXED_NOW, NOTE, render, script
    from tests.test_ui_data import write_fields
    from datetime import timedelta

    from ledger_mirror import outcomes

    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    write_cached_candles(tmp_path, ("BTC", "SOL", "ETH", "DOGE"), utc(2024, 12, 1), FIXED_NOW)
    monkeypatch.setattr(outcomes, "coverage_window", lambda moments, days: (min(moments) - timedelta(days=1), FIXED_NOW))
    script(monkeypatch, DRAFTS["clean"])
    base = ["--data-dir", str(tmp_path), "--offline", "look", str(SAMPLE), NOTE, "--fields", str(tmp_path / "notes_fields.jsonl")]
    assert main(base) == 0
    without = capsys.readouterr().out
    assert main(base + ["--journal", str(JOURNAL), "--journal-fields", str(JOURNAL_FIELDS)]) == 0
    with_diary = capsys.readouterr().out
    assert "diary: 10 entries, 9 with fields, 7 with a direction" in with_diary
    assert "Diary entries written without an order that read like this:" in with_diary and "Diary light (buy, 30-day scores):" in with_diary
    # every line of the run without the diary is still there, in the same order
    rest = iter(with_diary.splitlines())
    assert all(any(line == other for other in rest) for line in without.splitlines())
    assert "Diary" not in without and "diary" not in without


def test_load_demo_carries_the_diary_only_when_given(tmp_path, sample_backup, fake_store):
    from ledger_mirror.ui.data import load_demo
    from tests.test_ui_data import write_fields

    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    plain = load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=utc(2026, 9, 19))
    assert plain.journal is None
    with_diary = load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=utc(2026, 9, 19), journal=JOURNAL, journal_fields=JOURNAL_FIELDS)
    assert len(with_diary.journal) == 10 and list(with_diary.journal["type"]).count("none") == 3
    assert with_diary.table.equals(plain.table)


def test_the_app_reads_the_diary_arguments_the_command_passes(tmp_path):
    """The app imports Streamlit, so it is parsed in a child process (the data-layer tests assert Streamlit stays unimported here)."""
    import importlib.util
    import subprocess
    import sys

    if importlib.util.find_spec("streamlit") is None:  # not importorskip: that would import Streamlit into this process
        pytest.skip("the [ui] extra is not installed")
    paths = {"backup": SAMPLE, "notes": None, "exclude": None, "fields": None, "journal": JOURNAL, "journal_fields": JOURNAL_FIELDS}
    command = build_ui_command(paths, tmp_path, 8501, True, None)
    app_args = command[command.index("--") + 1:]
    code = "import sys; from ledger_mirror.ui.app import parse_args; a = parse_args(sys.argv[1:]); print(a.journal); print(a.journal_fields)"
    out = subprocess.run([sys.executable, "-c", code, *app_args], capture_output=True, text=True, check=True).stdout.splitlines()
    assert out == [str(JOURNAL), str(JOURNAL_FIELDS)]
