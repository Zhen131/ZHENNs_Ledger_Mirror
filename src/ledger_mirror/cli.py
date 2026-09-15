"""Command-line entry points. Every command reads a backup and writes only
under the data directory (git-ignored) or to stdout."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from .backup import load_backup, trades_frame
from .coverage import compute_coverage, coverage_report
from .disposition import compute_disposition
from .outcomes import DEFAULT_HORIZONS, ensure_candles, outcome_summary, score_trades
from .prices import CandleStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ledger-mirror")
    parser.add_argument("--data-dir", default="data", help="cache and output directory (git-ignored)")
    sub = parser.add_subparsers(dest="command", required=True)

    coverage = sub.add_parser("coverage", help="how many trades carry a note; counts only")
    coverage.add_argument("backup")

    candles = sub.add_parser("candles", help="download the hourly candles every trade needs")
    candles.add_argument("backup")

    outcomes = sub.add_parser("outcomes", help="score every trade at fixed horizons")
    outcomes.add_argument("backup")
    outcomes.add_argument("--out", default=None, help="CSV path for per-trade scores (default: <data-dir>/outcomes.csv)")

    disposition = sub.add_parser("disposition", help="disposition effect (Odean 1998)")
    disposition.add_argument("backup")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    backup = load_backup(args.backup)
    trades = trades_frame(backup)
    data_dir = Path(args.data_dir)

    if args.command == "coverage":
        print(coverage_report(compute_coverage(trades)))
        return 0

    store = CandleStore(data_dir)
    markets = ensure_candles(backup, trades, store)

    if args.command == "candles":
        for asset, (provider, symbol) in markets.items():
            frame = store.load(provider, symbol)
            print(f"{asset}: {provider} {symbol} {len(frame)} hourly candles")
        return 0

    if args.command == "outcomes":
        scored = score_trades(trades, store, markets)
        out = Path(args.out) if args.out else data_dir / "outcomes.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        scored.drop(columns=["raw_text", "note"]).to_csv(out, index=False)
        pd.set_option("display.width", 160)
        print(outcome_summary(scored).to_string(index=False, float_format=lambda v: f"{v:+.3f}"))
        print(f"\nper-trade scores written to {out} (no note text inside)")
        return 0

    if args.command == "disposition":
        print(compute_disposition(trades, store, markets).report())
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
