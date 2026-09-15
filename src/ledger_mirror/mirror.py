"""Layer 1, the mirror: what you said, what you did, what happened next.

Joins the extracted fields with the fixed-horizon scores and produces the
tables and charts the demo shows. Everything here is arithmetic on columns
that already exist; no model is called.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .schema import NoteFields

FIELD_COLUMNS = ("emotion", "intensity", "market_view", "expectation", "intent", "reason", "horizon", "forced", "self_control")


def load_fields(path: str | Path) -> dict[str, NoteFields]:
    """Read the JSONL written by ``ledger-mirror extract``."""
    result: dict[str, NoteFields] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        result[record["trade_id"]] = NoteFields.model_validate(record["fields"])
    return result


def mirror_table(scored: pd.DataFrame, fields_by_id: dict[str, NoteFields], horizons=(7, 30, 90)) -> pd.DataFrame:
    """One row per trade: the fields, the trade, the scores. Silent trades keep 'silent'."""
    rows = []
    for row in scored.itertuples():
        fields = fields_by_id.get(row.trade_id)
        record = {
            "trade_id": row.trade_id,
            "occurred_at": row.occurred_at,
            "asset_symbol": row.asset_symbol,
            "type": row.type,
            "has_raw_text": bool(row.has_raw_text),
        }
        for name in FIELD_COLUMNS:
            if fields is None:
                record[name] = "silent"
            else:
                value = getattr(fields, name)
                record[name] = str(value).lower() if name == "forced" else value.value
        for n in horizons:
            record[f"score_{n}d"] = getattr(row, f"score_{n}d")
        rows.append(record)
    return pd.DataFrame(rows)


def group_scores(table: pd.DataFrame, by: str, horizon: int = 30, min_count: int = 2) -> pd.DataFrame:
    """Mean score and hit rate per value of ``by`` (e.g. emotion). Counts only."""
    col = f"score_{horizon}d"
    due = table.dropna(subset=[col])
    grouped = (
        due.groupby(by)[col]
        .agg(trades="size", mean_score="mean", median_score="median", hit_rate=lambda s: float((s > 0).mean()))
        .reset_index()
    )
    grouped = grouped[grouped["trades"] >= min_count]
    return grouped.sort_values("mean_score").reset_index(drop=True)


def silence_statistics(table: pd.DataFrame, horizon: int = 30) -> pd.DataFrame:
    """Silent trades vs trades with a note: how many, and how they turned out."""
    col = f"score_{horizon}d"
    due = table.dropna(subset=[col]).copy()
    due["spoke"] = due["has_raw_text"].map({True: "with note", False: "silent"})
    return (
        due.groupby(["spoke", "type"])[col]
        .agg(trades="size", mean_score="mean", hit_rate=lambda s: float((s > 0).mean()))
        .reset_index()
    )


def chart_by_emotion(table: pd.DataFrame, path: str | Path, horizon: int = 30) -> Path:
    """Candidate chart (a): mean N-day score per stated emotion, horizontal bars."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    grouped = group_scores(table, "emotion", horizon)
    figure, axis = plt.subplots(figsize=(8, 0.5 * len(grouped) + 1.5))
    colors = ["#c0392b" if v < 0 else "#27ae60" for v in grouped["mean_score"]]
    axis.barh(grouped["emotion"], grouped["mean_score"] * 100, color=colors)
    for index, row in grouped.iterrows():
        axis.text(row["mean_score"] * 100, index, f"  n={row['trades']}, hit {row['hit_rate']:.0%}", va="center", fontsize=9)
    axis.axvline(0, color="black", linewidth=0.8)
    axis.set_xlabel(f"mean {horizon}-day score (%)  — positive = the decision was right")
    axis.set_title(f"What I said vs what happened {horizon} days later")
    figure.tight_layout()
    path = Path(path)
    figure.savefig(path, dpi=150)
    plt.close(figure)
    return path


def chart_timeline(table: pd.DataFrame, path: str | Path, horizon: int = 30) -> Path:
    """Candidate chart (b): every trade's N-day score over time, coloured by emotion."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    col = f"score_{horizon}d"
    due = table.dropna(subset=[col]).copy()
    due["when"] = pd.to_datetime(due["occurred_at"].str.slice(0, 10))
    figure, axis = plt.subplots(figsize=(10, 4.5))
    emotions = list(dict.fromkeys(due["emotion"]))
    palette = plt.get_cmap("tab20")
    for index, emotion in enumerate(emotions):
        subset = due[due["emotion"] == emotion]
        marker = "o" if emotion not in ("silent", "unstated") else "x"
        axis.scatter(subset["when"], subset[col] * 100, label=f"{emotion} (n={len(subset)})", color=palette(index % 20), marker=marker, s=40)
    axis.axhline(0, color="black", linewidth=0.8)
    axis.set_ylabel(f"{horizon}-day score (%)")
    axis.set_title(f"Every decision, scored {horizon} days later")
    axis.legend(fontsize=7, ncol=2)
    figure.tight_layout()
    path = Path(path)
    figure.savefig(path, dpi=150)
    plt.close(figure)
    return path
