"""Step 1 of the simulated ledger: learn the trader's overall habits as counts.

Reads one ledger backup (the demo ledger: real trades × one constant, so every
share and ratio is the real one) and writes ``habit_summary.json`` with
aggregates only:

- how the trades spread over coins, calendar months (UTC), weekdays and hours
  (UTC), and buy vs sell;
- the quantiles of one trade's total value divided by the median total value
  (unchanged by the constant).

No time, price, quantity or id of any single trade is written. The output
must go to a private directory outside the repository:

    python samples/simulated/summarize_habits.py \\
        --backup ~/Downloads/ledger-mirror-private/demo/demo-ledger-backup-v3.json \\
        --out ~/Downloads/ledger-mirror-private/simulated/habit_summary.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from ledger_mirror.backup import load_backup
from ledger_mirror.guard import repo_root

QUANTILES = (0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95)


def shares(counter: Counter, keys=None) -> dict[str, float]:
    total = sum(counter.values())
    keys = keys if keys is not None else sorted(counter, key=lambda k: (-counter[k], str(k)))
    return {str(k): round(counter.get(k, 0) / total, 6) for k in keys}


def quantile(sorted_values: list[float], q: float) -> float:
    """Linear interpolation between closest ranks (the pandas default)."""
    position = (len(sorted_values) - 1) * q
    low = int(position)
    high = min(low + 1, len(sorted_values) - 1)
    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * (position - low)


def relative_quantiles(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    median = quantile(ordered, 0.5)
    return {f"p{int(q * 100):02d}": round(quantile(ordered, q) / median, 4) for q in QUANTILES}


def summarize(backup_path: Path) -> dict:
    backup = load_backup(backup_path)
    trades = backup.trades
    moments = [t.occurred_utc for t in trades]
    months = Counter(m.strftime("%Y-%m") for m in moments)
    weekdays = Counter(m.weekday() for m in moments)
    hours = Counter(m.hour for m in moments)
    return {
        "about": "aggregates only: shares of trades by coin, month, weekday and hour (UTC); "
        "total value of one trade relative to the median. No single trade's time, price or id.",
        "trades": len(trades),
        "type_share": shares(Counter(t.type for t in trades), ["buy", "sell"]),
        "asset_share": shares(Counter(t.asset_symbol for t in trades)),
        "month_share": shares(months, sorted(months)),
        "weekday_share": shares(weekdays, list(range(7))),
        "hour_share": shares(hours, list(range(24))),
        "value_to_median_quantiles": {
            trade_type: relative_quantiles([float(t.total_value) for t in trades if t.type == trade_type])
            for trade_type in ("buy", "sell")
            if any(t.type == trade_type for t in trades)
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--backup", required=True, help="the demo ledger backup (read only)")
    parser.add_argument("--out", required=True, help="habit_summary.json in a private directory")
    args = parser.parse_args(argv)
    out = Path(args.out).expanduser().resolve()
    root = repo_root()
    if root is not None and (out == root or root in out.parents):
        print(f"refusing to write {out}: it is inside the repository; habits of a real ledger stay private", file=sys.stderr)
        return 2
    summary = summarize(Path(args.backup).expanduser())
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}: keys {', '.join(summary)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
