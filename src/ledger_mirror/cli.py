"""Command-line entry points. Every command reads a backup and writes only
under the data directory (git-ignored) or to stdout."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

from .backup import load_backup, trades_frame
from .coverage import compute_coverage, coverage_report
from .decisions import load_excluded_ids, mark_non_decisions
from .disposition import compute_disposition
from .guard import RealDataInsideRepoError, check_real_data_paths
from .i18n import DEFAULT_LANGUAGE, LANGUAGES
from .outcomes import DEFAULT_HORIZONS, ensure_candles, outcome_summary, score_trades
from .prices import CandleStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ledger-mirror")
    parser.add_argument("--data-dir", default="data", help="cache and output directory (git-ignored)")
    parser.add_argument("--offline", action="store_true", help="never fetch candles: use the cache as it is; moments past its end count as not due")
    sub = parser.add_subparsers(dest="command", required=True)

    coverage = sub.add_parser("coverage", help="how many trades carry the trader's own words; counts only")
    coverage.add_argument("backup")
    coverage.add_argument("--exclude", default=None, help="excluded_trade_ids.json from `ingest-recall`")

    candles = sub.add_parser("candles", help="download the hourly candles every trade needs")
    candles.add_argument("backup")

    outcomes = sub.add_parser("outcomes", help="score every trade at fixed horizons")
    outcomes.add_argument("backup")
    outcomes.add_argument("--out", default=None, help="CSV path for per-trade scores (default: <data-dir>/outcomes.csv)")

    disposition = sub.add_parser("disposition", help="disposition effect (Odean 1998)")
    disposition.add_argument("backup")
    disposition.add_argument("--exclude", default=None, help="excluded_trade_ids.json from `ingest-recall`")

    checkup = sub.add_parser("checkup", help="layer 2: six behavioural indicators from trades and candles only")
    checkup.add_argument("backup")
    checkup.add_argument("--exclude", default=None, help="excluded_trade_ids.json from `ingest-recall`")
    checkup.add_argument("--json", default=None, help="also write the indicators as JSON to this path (ratios and counts only)")

    extract = sub.add_parser("extract", help="break every note into fields with the local model")
    extract.add_argument("backup")
    extract.add_argument("--model", default=None, help="Ollama model name (default qwen2.5:7b)")
    extract.add_argument("--gold", default=None, help="intended labels JSON to score against")
    extract.add_argument("--baseline", action="store_true", help="also run the single-prompt baseline")
    extract.add_argument("--limit", type=int, default=None, help="only the first N notes")
    extract.add_argument("--notes", default=None, help="notes_sources.json from `ingest-recall`: its sentences replace or add to the ledger's own words")
    extract.add_argument("--out", default=None, help="JSONL path (default: <data-dir>/notes_fields.jsonl)")

    mirror = sub.add_parser("mirror", help="layer 1 and 2: the mirror table, grouped scores, silence, charts")
    mirror.add_argument("backup")
    mirror.add_argument("--fields", default=None, help="notes_fields.jsonl from `extract` (default: <data-dir>/notes_fields.jsonl)")
    mirror.add_argument("--charts-dir", default=None, help="where to write the PNG charts (default: <data-dir>/charts)")
    mirror.add_argument("--notes", default=None, help="notes_sources.json: sentence sources for the table (default: ledger words = at_the_time)")
    mirror.add_argument("--exclude", default=None, help="excluded_trade_ids.json from `ingest-recall`")

    look = sub.add_parser("look", help="layer 3: a thought now, similar moments then, what happened next")
    look.add_argument("backup")
    look.add_argument("thought")
    look.add_argument("--fields", default=None)
    look.add_argument("--model", default=None)
    look.add_argument("--notes", default=None, help="notes_sources.json: sentence sources for the table")
    look.add_argument("--exclude", default=None, help="excluded_trade_ids.json from `ingest-recall`")
    look.add_argument("--journal", default=None, help="journal.jsonl: diary entries written without an order, looked at apart from the trades")
    look.add_argument("--journal-fields", default=None, help="journal_fields.jsonl: the extracted fields of those entries")

    demo = sub.add_parser("make-demo", help="the demo ledger: every quantity × k, one opening deposit, the trader's own words")
    demo.add_argument("backup", help="the real export (read only)")
    demo.add_argument("--k", default=None, help="the masking constant: a decimal string with at most 6 decimal places; never written anywhere")
    demo.add_argument("--cash", default="10000", help="the single opening deposit in USDT (default 10000)")
    demo.add_argument("--notes", default=None, help="notes_sources.json from `ingest-recall`")
    demo.add_argument("--exclude", default=None, help="excluded_trade_ids.json from `ingest-recall`")
    demo.add_argument("--gold", default=None, help="gold.json from `ingest-recall`")
    demo.add_argument("--out", required=True, help="directory for the demo ledger and its four side files")
    demo.add_argument("--name", default="demo-ledger-backup-v3.json", help="file name of the demo ledger (must contain -backup-)")
    demo.add_argument("--show-max-k", action="store_true", help="print the largest k that keeps cash >= 0 (terminal only)")
    demo.add_argument("--no-verify", action="store_true", help="skip the checkup equality run (it needs candles)")

    strict = sub.add_parser("strict-check", help="re-run the ledger's own import rules on a backup file")
    strict.add_argument("backup")

    recall = sub.add_parser("ingest-recall", help="read the recall sheet: notes_sources.json, excluded_trade_ids.json, gold.json")
    recall.add_argument("sheet", help="the Markdown recall sheet")
    recall.add_argument("--backup", required=True, help="the export the sheet refers to")
    recall.add_argument("--out", required=True, help="directory for the three output files (private when the sheet is real)")

    sub.add_parser("crowd", help="the crowd's mood: fetch alternative.me's Fear & Greed Index into <data-dir>/crowd/ and print the last 7 days (with --offline, only read the cache)")

    ui = sub.add_parser("ui", help="the demo pages in a browser: check-up, mirror, look before you leap (needs the [ui] extra)")
    ui.add_argument("backup", nargs="?", default=None, help="a backup file; or give --demo-dir and let the names be inferred")
    ui.add_argument("--demo-dir", default=None, help="a directory holding exactly one *-backup-*.json; its notes_sources_demo.json, excluded_trade_ids_demo.json, notes_fields.jsonl, journal.jsonl and journal_fields.jsonl are used when present and skipped when not")
    ui.add_argument("--notes", default=None, help="notes_sources.json (overrides the inferred one)")
    ui.add_argument("--exclude", default=None, help="excluded_trade_ids.json (overrides the inferred one)")
    ui.add_argument("--fields", default=None, help="notes_fields.jsonl from `extract` (overrides the inferred one; default otherwise: <data-dir>/notes_fields.jsonl)")
    ui.add_argument("--journal", default=None, help="journal.jsonl (overrides the inferred one)")
    ui.add_argument("--journal-fields", default=None, help="journal_fields.jsonl (overrides the inferred one)")
    ui.add_argument("--model", default=None, help="Ollama model for page 3 (default qwen2.5:7b)")
    ui.add_argument("--lang", choices=LANGUAGES, default=DEFAULT_LANGUAGE, help="interface language to open in (default en); the sidebar switch and ?lang= in the URL override it")
    ui.add_argument("--simulated", action="store_true", help="show the simulated-ledger banner on every page (it shows by itself when the backup's name starts with simulated-)")
    ui.add_argument("--port", type=int, default=8501)
    ui.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    data_dir = Path(args.data_dir)
    if args.command == "strict-check":
        return run_strict_check(args)
    if args.command == "ui":
        return run_ui(args, data_dir)
    if args.command == "crowd":
        return run_crowd(args, data_dir)
    try:
        check_real_data_paths(
            args.backup,
            [data_dir, getattr(args, "out", None), getattr(args, "json", None), getattr(args, "charts_dir", None)],
            side_files=[getattr(args, name, None) for name in ("notes", "gold", "exclude", "sheet", "journal", "journal_fields")],
        )
    except RealDataInsideRepoError as error:
        print(error, file=sys.stderr)
        return 2
    if args.command == "ingest-recall":
        return run_ingest_recall(args)
    if args.command == "make-demo":
        return run_make_demo(args, data_dir)
    backup = load_backup(args.backup)
    trades = trades_frame(backup)
    trades = mark_non_decisions(trades, backup.asset_transfers, load_excluded_ids(getattr(args, "exclude", None)))

    if args.command == "coverage":
        print(coverage_report(compute_coverage(trades)))
        return 0

    if args.command == "extract":
        return run_extract(args, trades, data_dir)

    store = CandleStore(data_dir, offline=args.offline)
    markets = ensure_candles(backup, trades, store)
    if args.offline:
        print(store.offline_note())

    if args.command == "candles":
        for asset, (provider, symbol) in markets.items():
            frame = store.load(provider, symbol)
            print(f"{asset}: {provider} {symbol} {len(frame)} hourly candles")
        return 0

    if args.command == "outcomes":
        scored = score_trades(trades, store, markets)
        out = Path(args.out) if args.out else data_dir / "outcomes.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        scored.drop(columns=[c for c in ("raw_text", "note", "words") if c in scored]).to_csv(out, index=False)
        pd.set_option("display.width", 160)
        print(outcome_summary(scored).to_string(index=False, float_format=lambda v: f"{v:+.3f}"))
        print(f"\nper-trade scores written to {out} (no note text inside)")
        return 0

    if args.command == "disposition":
        print(compute_disposition(trades, store, markets).report())
        return 0

    if args.command == "checkup":
        from .checkup import checkup_report, compute_checkup

        indicators = compute_checkup(score_trades(trades, store, markets), store, markets)
        print(checkup_report(indicators))
        if args.json:
            out = Path(args.json)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps({k: v.as_dict() for k, v in indicators.items()}, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"\nindicators written to {out}")
        return 0

    if args.command in ("mirror", "look"):
        from .mirror import chart_quadrants, chart_timeline, group_scores, quadrant_groups, silence_statistics, spoken
        from .ui.data import prepare_table

        fields_path = Path(args.fields) if args.fields else data_dir / "notes_fields.jsonl"
        from .verdict import LOOK_HORIZONS

        horizons = LOOK_HORIZONS if args.command == "look" else (7, 30, 90)  # the mirror CSV keeps its three score columns
        bundle = prepare_table(trades, store, markets, fields_path=fields_path, notes_path=args.notes, horizons=horizons)
        if bundle.fields_note:
            print(bundle.fields_note)
        table = bundle.table
        pd.set_option("display.width", 200)

        if args.command == "mirror":
            charts_dir = Path(args.charts_dir) if args.charts_dir else data_dir / "charts"
            charts_dir.mkdir(parents=True, exist_ok=True)
            noted = spoken(table)
            print(f"Decision trades in the table: {len(table)}; with words: {len(noted)} "
                  + "(" + ", ".join(f"{k} {v}" for k, v in table["source"].value_counts().sort_index().items()) + ")")
            print("\nMean 30-day score by valence (trades with words, n >= 2):")
            print(group_scores(noted, "valence").to_string(index=False, float_format=lambda v: f"{v:+.3f}"))
            print("\nBy reason:")
            print(group_scores(noted, "reason").to_string(index=False, float_format=lambda v: f"{v:+.3f}"))
            print("\nValence × arousal quadrants (30 days; fewer than 3 = hollow):")
            groups, excluded = quadrant_groups(table)
            for group in groups:
                mean = "—" if group["mean_score"] is None else f"{group['mean_score']:+.3f}"
                print(f"  {group['valence']:<8} × {group['arousal']:<9} n={group['n']:<3} mean {mean}{'  (hollow)' if group['hollow'] else ''}")
            print(f"  not in any quadrant (neutral or unstated): {excluded}")
            print("\nSilent vs with words (30 days):")
            print(silence_statistics(table).to_string(index=False, float_format=lambda v: f"{v:+.3f}"))
            print("\nDisposition effect:")
            print(compute_disposition(trades, store, markets).report())
            a = chart_quadrants(table, charts_dir / "quadrants_30d.png")
            b = chart_timeline(table, charts_dir / "timeline_30d.png")
            table.to_csv(data_dir / "mirror_table.csv", index=False)
            print(f"\ncharts: {a}, {b}; table: {data_dir / 'mirror_table.csv'}")
            return 0

        from .agents.client import DEFAULT_MODEL, LocalModel
        from .agents.pipeline import ExtractionPipeline
        from .agents.summarizer import Summarizer
        from .i18n import text
        from .look import build_look, look_template

        diary = None
        if args.journal:
            diary, diary_note = load_diary(backup, store, args.journal, args.journal_fields)
            print(diary_note)
        model = LocalModel(model=args.model or DEFAULT_MODEL)
        run = ExtractionPipeline(model).run(args.thought)
        look = build_look(run.fields, table, diary)
        print("Fields:", run.fields.model_dump_json(exclude={"evidence", "summary_en"}))
        print("\nFact sheet:\n" + look.sheet())
        paragraph, source = Summarizer(model).run(look.model_sheet(), look_template(look))  # the model reads the light's horizon only (55B S-1)
        print(f"\nMirror ({source}):\n{paragraph}")
        light = look.light
        print(f"\nLight ({look.main}, {look.days}-day scores): {text('en', f'verdict.level.{light.level}')} "
              f"— similar due {light.group_due}, right {light.group_right}; usual due {light.usual.due}, right {light.usual.right}")
        if look.journal is not None:
            light = look.journal.light
            print(f"Diary light ({look.journal.main}, {look.days}-day scores): {text('en', f'verdict.level.{light.level}')} "
                  f"— similar entries {len(look.journal.facts.matched)}, due {light.group_due}, right {light.group_right}; "
                  f"usual due {light.usual.due}, right {light.usual.right}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())


def load_diary(backup, store: CandleStore, journal: str | Path, journal_fields: str | Path | None, now=None) -> tuple[pd.DataFrame, str]:
    """The diary's table and one line saying what was read (``look`` prints it)."""
    from .journal import journal_markets, journal_table, load_journal, load_journal_fields

    entries = load_journal(journal)
    fields = load_journal_fields(journal_fields) if journal_fields else {}
    table = journal_table(entries, fields, store, journal_markets(backup, entries, store), now=now)
    directed = int(table["type"].isin(("buy", "sell")).sum()) if len(table) else 0
    note = f"diary: {len(entries)} entries, {sum(1 for e in entries if e.id in fields)} with fields, {directed} with a direction"
    if not journal_fields:
        note += " (no --journal-fields: no entry has fields, so none has a direction)"
    return table, note


def sentences_to_extract(trades: pd.DataFrame, notes: dict[str, dict[str, str]] | None = None) -> list[tuple[str, str, str]]:
    """(trade_id, text, source) for every sentence to break into fields.

    A trade with the trader's own words in the ledger contributes them
    (``at_the_time``); an entry in ``notes_sources.json`` replaces those words
    or adds a sentence to a trade that had none. Whether the trade is a
    decision does not matter here: every sentence is worth reading.
    """
    notes = notes or {}
    rows: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for row in trades.itertuples():
        trade_id = str(row.trade_id)
        entry = notes.get(trade_id)
        if entry and entry.get("text"):
            rows.append((trade_id, entry["text"], entry.get("source", "recalled")))
            seen.add(trade_id)
        elif bool(getattr(row, "has_words", False)) and isinstance(row.words, str):
            rows.append((trade_id, row.words, "at_the_time"))
            seen.add(trade_id)
    for trade_id, entry in notes.items():
        if trade_id not in seen and entry.get("text"):
            rows.append((trade_id, entry["text"], entry.get("source", "recalled")))
    return rows


def run_extract(args, trades: pd.DataFrame, data_dir: Path) -> int:
    from .agents.baseline import Baseline
    from .agents.client import DEFAULT_MODEL, LocalModel
    from .agents.pipeline import ExtractionPipeline
    from .evaluate import filled_counts, load_gold, score, score_keywords, stated_count
    from .recall import load_notes_sources
    from .schema import KEYWORD_FIELDS, STATED_FIELDS

    notes = load_notes_sources(args.notes)
    sentences = sentences_to_extract(trades, notes)
    unknown = sum(1 for trade_id, _, _ in sentences if trade_id not in set(trades["trade_id"].astype(str)))
    if args.limit:
        sentences = sentences[: args.limit]
    if not sentences:
        print("没有可评的句子 (no sentence to extract: no trade carries the trader's own words and --notes is empty)")
        return 0
    if unknown:
        print(f"note: {unknown} sentence(s) in --notes belong to trade ids not in this export; they are still extracted")
    model = LocalModel(model=args.model or DEFAULT_MODEL)
    pipeline = ExtractionPipeline(model)
    baseline = Baseline(LocalModel(model=args.model or DEFAULT_MODEL)) if args.baseline else None

    out = Path(args.out) if args.out else data_dir / "notes_fields.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    fields_by_id, baseline_by_id = {}, {}
    rounds, accepted, dropped, repaired = [], 0, 0, 0
    sources: dict[str, int] = {}
    started = time.perf_counter()
    with out.open("w", encoding="utf-8") as handle:
        for index, (trade_id, text, source) in enumerate(sentences, start=1):
            sources[source] = sources.get(source, 0) + 1
            run = pipeline.run(text)
            fields_by_id[trade_id] = run.fields
            rounds.append(run.rounds)
            accepted += int(run.accepted)
            dropped += len(run.dropped)
            repaired += len(run.repaired)
            record = {
                "trade_id": trade_id,
                "note": text,
                "source": source,
                "fields": run.fields.model_dump(),
                "rounds": run.rounds,
                "accepted": run.accepted,
                "problems": [h.problems for h in run.history],
                "repaired": run.repaired,
                "dropped": run.dropped,
            }
            if baseline:
                base = baseline.run(text)
                baseline_by_id[trade_id] = base
                record["baseline"] = base.model_dump()
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(f"[{index}/{len(sentences)}] {trade_id} ({source}) rounds={run.rounds} accepted={run.accepted} "
                  f"stated={stated_count(run.fields)} dropped={run.dropped}", flush=True)

    elapsed = time.perf_counter() - started
    noted = sentences
    print()
    print(f"Sentences: {len(sentences)} (" + ", ".join(f"{k} {v}" for k, v in sorted(sources.items())) + f")  accepted: {accepted}  "
          f"mean rounds: {sum(rounds) / len(rounds):.2f}  evidence re-asked: {repaired}  fields dropped: {dropped}")
    print(f"Wall time: {elapsed:.0f}s  model time: {model.total_seconds():.0f}s  "
          f"calls: {len(model.calls)}  per sentence: {elapsed / len(sentences):.1f}s")
    if baseline:
        print(f"Baseline model time: {baseline.model.total_seconds():.0f}s  calls: {len(baseline.model.calls)}")
    def print_filled(label: str, by_id: dict) -> None:
        counts = filled_counts(by_id, STATED_FIELDS)
        print(f"{label} fields filled / unstated over {len(by_id)} notes: " + ", ".join(f"{k} {v[0]}/{v[1]}" for k, v in counts.items()))
        keyword = filled_counts(by_id, KEYWORD_FIELDS)
        print(f"{label} keyword fields (not compared): " + ", ".join(f"{k} {v[0]}/{v[1]}" for k, v in keyword.items()))

    print()
    print_filled("Multi-agent", fields_by_id)
    if baseline:
        print_filled("Baseline", baseline_by_id)
    if args.gold:
        gold = load_gold(args.gold)
        print("\nMulti-agent (six model fields):")
        result = score(fields_by_id, gold)
        print(result.report())
        for miss in result.misses:
            print(f"    miss {miss[0]} {miss[1]}: got {miss[2]!r}, expected one of {miss[3]}")
        keyword = score_keywords(fields_by_id, gold)
        if keyword.checked:
            print("Keyword fields (certainty, self_control; same code for both runs):")
            print(keyword.report())
        if baseline:
            print("\nBaseline (six model fields):")
            base_result = score(baseline_by_id, gold)
            print(base_result.report())
            for miss in base_result.misses:
                print(f"    miss {miss[0]} {miss[1]}: got {miss[2]!r}, expected one of {miss[3]}")
            print(
                f"\nSummary: accuracy multi-agent {result.accuracy:.1%} vs baseline {base_result.accuracy:.1%}; "
                f"wrong fields {result.wrong} vs {base_result.wrong}; seconds per sentence {elapsed / len(noted):.1f}"
            )
    print(f"\nrecords written to {out}")
    return 0


def run_ingest_recall(args) -> int:
    from .recall import RecallSheetError, ingest_recall

    backup = load_backup(args.backup)
    at_the_time = {trade.id: trade.words for trade in backup.trades if trade.has_words}
    known_ids = {trade.id for trade in backup.trades}
    text = Path(args.sheet).read_text(encoding="utf-8")
    try:
        result = ingest_recall(text, at_the_time, known_ids)
    except RecallSheetError as error:
        print(f"recall sheet: {error}", file=sys.stderr)
        return 2
    paths = result.write(args.out)
    print(result.summary())
    print("written: " + ", ".join(str(p) for p in paths.values()))
    return 0


def run_strict_check(args) -> int:
    from .strict_check import strict_check, strict_check_report

    path = Path(args.backup)
    if not path.is_file():
        print(f"strict-check: file not found: {path}", file=sys.stderr)
        return 2
    raw = json.loads(path.read_text(encoding="utf-8"))
    problems = strict_check(raw)
    print(strict_check_report(problems))
    return 1 if problems else 0


def run_make_demo(args, data_dir: Path) -> int:
    from datetime import datetime, timezone
    from decimal import Decimal

    from .backup import parse_backup
    from .demo_ledger import DemoLedgerError, load_json, make_demo, max_k, parse_k, remap_ids, write_json
    from .recall import load_notes_sources
    from .strict_check import strict_check, strict_check_report

    if "-backup-" not in args.name:
        print("--name must contain -backup- so the file is caught by .gitignore", file=sys.stderr)
        return 2
    raw = json.loads(Path(args.backup).read_text(encoding="utf-8"))
    try:
        try:
            cash = Decimal(args.cash)
        except Exception:
            raise DemoLedgerError("--cash must be a decimal number") from None
        if not cash.is_finite() or cash <= 0:
            raise DemoLedgerError("--cash must be greater than 0")
        if args.show_max_k:
            limit = max_k(raw, cash)
            print("largest k that keeps cash >= 0:", "unbounded" if limit is None else format(limit, "f"))
            if args.k is None:
                return 0
        if args.k is None:
            print("--k is required to generate a demo ledger", file=sys.stderr)
            return 2
        k = parse_k(args.k)
        notes = load_notes_sources(args.notes)
        excluded = load_json(args.exclude, [])
        gold = load_json(args.gold, {})
        now = datetime.now(timezone.utc)
        demo, id_map, report = make_demo(raw, k, cash, notes, now=now)
    except DemoLedgerError as error:
        print(f"make-demo: {error}", file=sys.stderr)
        return 1
    out = Path(args.out)
    demo_path = write_json(demo, out / args.name)
    write_json(id_map, out / "id_map.json")
    notes_demo, excluded_demo, gold_demo = remap_ids(id_map, notes, excluded, gold)
    write_json(notes_demo, out / "notes_sources_demo.json")
    write_json(excluded_demo, out / "excluded_trade_ids_demo.json")
    write_json(gold_demo, out / "gold_demo.json")
    print(report.summary())
    print(f"written: {demo_path} (+ id_map.json, notes_sources_demo.json, excluded_trade_ids_demo.json, gold_demo.json)")

    problems = strict_check(demo)
    print(strict_check_report(problems))
    if problems:
        return 1
    demo_backup = parse_backup(demo)
    print(f"parse_backup reads it back: {len(demo_backup.trades)} trades")
    if args.no_verify:
        return 0

    from .checkup import compare_checkups, compute_checkup

    store = CandleStore(data_dir, offline=args.offline)
    original = parse_backup(raw)
    original_trades = mark_non_decisions(trades_frame(original), original.asset_transfers, {str(i) for i in excluded})
    demo_trades = mark_non_decisions(trades_frame(demo_backup), demo_backup.asset_transfers, set(excluded_demo))
    markets = ensure_candles(original, original_trades, store)
    if args.offline:
        print(store.offline_note())
    left = compute_checkup(score_trades(original_trades, store, markets, now=now), store, markets, now=now)
    right = compute_checkup(score_trades(demo_trades, store, markets, now=now), store, markets, now=now)
    worst, bad = compare_checkups(left, right, rel_tol=1e-6)
    print(f"checkup on the original vs the demo: max relative difference {worst:.2e} over every number of the six indicators")
    if bad:
        print("outside tolerance:")
        for line in bad[:20]:
            print("  " + line)
        return 1
    print("all six indicators agree (relative error <= 1e-6)")
    return 0


# ---------------------------------------------------------------- crowd


def run_crowd(args, data_dir: Path, get=None) -> int:
    """Update the crowd cache (one request to alternative.me, nothing from the ledger in it) and print it;
    with --offline print the cache as it is. No cache offline is a line, not an error."""
    from .crowd import CrowdError, report, update

    try:
        frame = update(data_dir, offline=args.offline, get=get)
    except (CrowdError, OSError) as error:
        print(f"crowd: {error}", file=sys.stderr)
        return 2
    print(report(frame, data_dir))
    return 0


# ---------------------------------------------------------------- ui

class UiPathError(ValueError):
    """A file the demo pages need is missing or ambiguous."""


DEMO_SIDE_FILES = {
    "notes": "notes_sources_demo.json",
    "exclude": "excluded_trade_ids_demo.json",
    "fields": "notes_fields.jsonl",
    "journal": "journal.jsonl",
    "journal_fields": "journal_fields.jsonl",
}


def resolve_ui_paths(args, data_dir: Path) -> dict[str, Path | None]:
    """The backup and side files the pages read. With --demo-dir the backup must be the one
    *-backup-*.json there; each side file with its standard name is used when present and
    skipped, with a line on the terminal, when not. Explicit arguments override the inference,
    and an explicit file that does not exist is an error."""
    backup = Path(args.backup) if args.backup else None
    chosen = {name: (Path(getattr(args, name)) if getattr(args, name, None) else None) for name in DEMO_SIDE_FILES}
    for name, path in chosen.items():
        if path is not None and not path.is_file():
            raise UiPathError(f"--{name.replace('_', '-')}: file not found: {path}")
    missing: list[Path] = []
    if args.demo_dir:
        demo = Path(args.demo_dir)
        if not demo.is_dir():
            raise UiPathError(f"--demo-dir {demo} is not a directory")
        if backup is None:
            found = sorted(demo.glob("*-backup-*.json"))
            if len(found) != 1:
                raise UiPathError(f"--demo-dir {demo} must hold exactly one *-backup-*.json, found {len(found)}")
            backup = found[0]
        for name, file_name in DEMO_SIDE_FILES.items():
            if chosen[name] is None:
                if (demo / file_name).is_file():
                    chosen[name] = demo / file_name
                else:
                    missing.append(demo / file_name)
    if backup is None:
        raise UiPathError("give a backup file or --demo-dir")
    if not backup.is_file():
        raise UiPathError(f"backup not found: {backup}")
    if chosen["fields"] is None and (data_dir / "notes_fields.jsonl").is_file():
        chosen["fields"] = data_dir / "notes_fields.jsonl"
    for path in missing:
        if not (path.name == "notes_fields.jsonl" and chosen["fields"] is not None):
            print(f"ui: no {path.name} in {path.parent}; going on without it")
    return {"backup": backup, **chosen}


def build_ui_command(paths: dict[str, Path | None], data_dir: Path, port: int, offline: bool, model: str | None, lang: str = DEFAULT_LANGUAGE,
                     simulated: bool = False) -> list[str]:
    """The `streamlit run` command line: theme flags first, the app's own arguments after `--`."""
    from .ui.theme import STREAMLIT_THEME

    app = Path(__file__).resolve().parent / "ui" / "app.py"
    command = [sys.executable, "-m", "streamlit", "run", str(app), "--server.port", str(port)]
    for key, value in STREAMLIT_THEME.items():
        command += [f"--{key}", value]
    command += ["--", "--backup", str(paths["backup"]), "--data-dir", str(data_dir)]
    for name in ("notes", "exclude", "fields", "journal", "journal_fields"):
        if paths.get(name) is not None:
            command += [f"--{name.replace('_', '-')}", str(paths[name])]
    if model:
        command += ["--model", model]
    command += ["--lang", lang]
    if offline:
        command.append("--offline")
    if simulated:
        command.append("--simulated")
    return command


def _open_browser_when_ready(url: str, health: str, timeout: float = 30.0) -> None:
    import urllib.request
    import webbrowser

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(health, timeout=1) as response:
                if response.status == 200:
                    webbrowser.open(url)
                    return
        except Exception:
            pass
        time.sleep(0.5)


def run_ui(args, data_dir: Path) -> int:
    import importlib.util
    import subprocess
    import threading

    if importlib.util.find_spec("streamlit") is None:
        print("ui: streamlit is not installed; run  pip install -e \".[dev,ui]\"", file=sys.stderr)
        return 2
    try:
        paths = resolve_ui_paths(args, data_dir)
    except UiPathError as error:
        print(f"ui: {error}", file=sys.stderr)
        return 2
    try:
        check_real_data_paths(paths["backup"], [data_dir], side_files=[paths[name] for name in DEMO_SIDE_FILES])
    except RealDataInsideRepoError as error:
        print(error, file=sys.stderr)
        return 2
    command = build_ui_command(paths, data_dir, args.port, args.offline, args.model, args.lang, args.simulated)
    url = f"http://localhost:{args.port}"
    print(f"ui: opening {url} (Ctrl-C stops it); nothing is written", flush=True)
    if not args.no_browser:
        threading.Thread(target=_open_browser_when_ready, args=(url, f"{url}/_stcore/health"), daemon=True).start()
    try:
        return subprocess.call(command)
    except KeyboardInterrupt:
        return 0
