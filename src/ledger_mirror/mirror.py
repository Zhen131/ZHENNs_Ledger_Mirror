"""Layer 1, the mirror: what you said, what you did, what happened next.

Joins the extracted fields with the fixed-horizon scores and produces the
tables and charts the demo shows. Everything here is arithmetic on columns
that already exist; no model is called. Trades marked ``non_decision`` are
left out of the table altogether; every row carries a ``source``:
``at_the_time`` (the ledger's own words), ``recalled`` / ``journal`` (from
``notes_sources.json``) or ``silent``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .schema import ALL_FIELDS, NoteFields

FIELD_COLUMNS = ALL_FIELDS
SOURCES = ("at_the_time", "recalled", "journal", "silent")
QUADRANTS = (("positive", "calm"), ("positive", "activated"), ("negative", "calm"), ("negative", "activated"))
MIN_GROUP = 3  # a quadrant with fewer rows is drawn hollow; a group with fewer matches gets no average


def load_fields(path: str | Path) -> dict[str, NoteFields]:
    """Read the JSONL written by ``ledger-mirror extract``."""
    result: dict[str, NoteFields] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        result[record["trade_id"]] = NoteFields.model_validate(record["fields"])
    return result


def source_of(trade_id: str, has_words: bool, notes: dict[str, dict[str, str]] | None) -> str:
    entry = (notes or {}).get(trade_id)
    if entry and entry.get("text"):
        return entry.get("source", "recalled")
    return "at_the_time" if has_words else "silent"


def mirror_table(
    scored: pd.DataFrame,
    fields_by_id: dict[str, NoteFields],
    notes: dict[str, dict[str, str]] | None = None,
    horizons=(7, 30, 90),
) -> pd.DataFrame:
    """One row per decision trade: source, the eight fields, the trade, the scores."""
    rows = []
    for row in scored.itertuples():
        if bool(getattr(row, "non_decision", False)):
            continue
        has_words = bool(getattr(row, "has_words", getattr(row, "has_raw_text", False)))
        fields = fields_by_id.get(row.trade_id)
        record = {
            "trade_id": row.trade_id,
            "occurred_at": row.occurred_at,
            "asset_symbol": row.asset_symbol,
            "type": row.type,
            "source": source_of(str(row.trade_id), has_words, notes),
            "has_words": has_words,
        }
        for name in FIELD_COLUMNS:
            record[name] = "silent" if fields is None else fields.value_of(name)
        for n in horizons:
            record[f"score_{n}d"] = getattr(row, f"score_{n}d")
        rows.append(record)
    table = pd.DataFrame(rows)
    if table.empty:
        table = pd.DataFrame(columns=["trade_id", "occurred_at", "asset_symbol", "type", "source", "has_words", *FIELD_COLUMNS, *[f"score_{n}d" for n in horizons]])
    return table


def spoken(table: pd.DataFrame) -> pd.DataFrame:
    """Rows that carry the trader's words (from the ledger or the recall sheet)."""
    if "source" in table:
        return table[table["source"] != "silent"]
    return table[table["has_words"]] if "has_words" in table else table[table["has_raw_text"]]


def group_scores(table: pd.DataFrame, by: str, horizon: int = 30, min_count: int = 2) -> pd.DataFrame:
    """Mean score and hit rate per value of ``by`` (e.g. valence). Counts only."""
    col = f"score_{horizon}d"
    due = table.dropna(subset=[col])
    if due.empty:
        return pd.DataFrame(columns=[by, "trades", "mean_score", "median_score", "hit_rate"])
    grouped = (
        due.groupby(by)[col]
        .agg(trades="size", mean_score="mean", median_score="median", hit_rate=lambda s: float((s > 0).mean()))
        .reset_index()
    )
    grouped = grouped[grouped["trades"] >= min_count]
    return grouped.sort_values("mean_score").reset_index(drop=True)


def silence_statistics(table: pd.DataFrame, horizon: int = 30) -> pd.DataFrame:
    """Silent trades vs trades with words: how many, and how they turned out."""
    col = f"score_{horizon}d"
    due = table.dropna(subset=[col]).copy()
    if due.empty:
        return pd.DataFrame(columns=["spoke", "type", "trades", "mean_score", "hit_rate"])
    if "source" in due:
        due["spoke"] = (due["source"] != "silent").map({True: "with words", False: "silent"})
    else:
        due["spoke"] = due["has_words"].map({True: "with words", False: "silent"})
    return (
        due.groupby(["spoke", "type"])[col]
        .agg(trades="size", mean_score="mean", hit_rate=lambda s: float((s > 0).mean()))
        .reset_index()
    )


def quadrant_groups(table: pd.DataFrame, horizon: int = 30, min_group: int = MIN_GROUP) -> tuple[list[dict], int]:
    """The four valence × arousal groups with n and mean score; and how many noted rows fall outside them."""
    col = f"score_{horizon}d"
    noted = spoken(table)
    groups = []
    inside = 0
    for valence, arousal in QUADRANTS:
        subset = noted[(noted["valence"] == valence) & (noted["arousal"] == arousal)]
        inside += len(subset)
        due = subset[col].dropna()
        groups.append(
            {
                "valence": valence,
                "arousal": arousal,
                "n": int(len(due)),
                "mean_score": float(due.mean()) if len(due) else None,
                "hollow": len(due) < min_group,
            }
        )
    excluded = int(len(noted) - inside)  # neutral valence, or valence / arousal unstated or silent
    return groups, excluded


def chart_quadrants(table: pd.DataFrame, path: str | Path, horizon: int = 30) -> Path:
    """Screen 2's chart: mean N-day score per valence × arousal quadrant; n < 3 drawn hollow."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    groups, excluded = quadrant_groups(table, horizon)
    figure, axis = plt.subplots(figsize=(8, 4))
    labels = [f"{g['valence']} × {g['arousal']}" for g in groups]
    values = [(g["mean_score"] or 0.0) * 100 for g in groups]
    for index, group in enumerate(groups):
        value = values[index]
        color = "#c0392b" if value < 0 else "#27ae60"
        if group["hollow"]:
            axis.barh(index, value, color="none", edgecolor=color, linewidth=1.5, linestyle="--")
        else:
            axis.barh(index, value, color=color)
        axis.text(value, index, f"  n={group['n']}" + ("  (too few to trust)" if group["hollow"] else ""), va="center", fontsize=9)
    axis.set_yticks(range(len(groups)))
    axis.set_yticklabels(labels)
    axis.axvline(0, color="black", linewidth=0.8)
    axis.set_xlabel(f"mean {horizon}-day score (%)  — positive = the decision was right")
    axis.set_title(f"How I felt vs what happened {horizon} days later")
    silent = int((table["source"] == "silent").sum()) if "source" in table else 0
    figure.text(0.01, 0.01, f"hollow bars: fewer than {MIN_GROUP} trades. Not shown: {excluded} noted trades with neutral or unstated feeling; {silent} silent trades.", fontsize=7)
    figure.tight_layout(rect=(0, 0.05, 1, 1))
    path = Path(path)
    figure.savefig(path, dpi=150)
    plt.close(figure)
    return path


def chart_timeline(table: pd.DataFrame, path: str | Path, horizon: int = 30) -> Path:
    """Second chart: every trade's N-day score over time, coloured by valence."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    col = f"score_{horizon}d"
    due = table.dropna(subset=[col]).copy()
    due["when"] = pd.to_datetime(due["occurred_at"].str.slice(0, 10))
    figure, axis = plt.subplots(figsize=(10, 4.5))
    valences = list(dict.fromkeys(due["valence"]))
    palette = plt.get_cmap("tab10")
    for index, valence in enumerate(valences):
        subset = due[due["valence"] == valence]
        marker = "o" if valence not in ("silent", "unstated") else "x"
        axis.scatter(subset["when"], subset[col] * 100, label=f"{valence} (n={len(subset)})", color=palette(index % 10), marker=marker, s=40)
    axis.axhline(0, color="black", linewidth=0.8)
    axis.set_ylabel(f"{horizon}-day score (%)")
    axis.set_title(f"Every decision, scored {horizon} days later")
    axis.legend(fontsize=7, ncol=2)
    figure.tight_layout()
    path = Path(path)
    figure.savefig(path, dpi=150)
    plt.close(figure)
    return path
