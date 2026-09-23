"""The light on page 3: how far ahead it looks, and how moments like this one
turned out against everything you usually do.

The light looks as far ahead as the thought itself says. The extractor
already fills ``horizon``; each value picks one of the scored horizons
(50A D-4, 52B S-1):

| horizon  | intraday | days | weeks | months | years | unstated |
| light at | 1 day    | 7    | 30    | 90     | 120   | 30       |

120 days is the longest horizon the scores reach. The look table therefore
carries five score columns (``LOOK_HORIZONS``); the fact sheet keeps its
7, 30 and 90 day lines and gains one more when the light looks at 1 or 120
days. Everything here is arithmetic on columns that already exist.

**The usual** (50A D-4, 52B S-2): every decision of the same type (buy or
sell) in the same table whose score at the light's horizon is due — with or
without words, the similar ones included. The diary has its own usual: the
entries leaning the same way.

**The light**, one per type: fewer than five similar ones due → too few to
judge; otherwise draw as many from the usual, without replacement, 2000
times. If a share of right ones (score > 0) at or below the group's comes up
in fewer than 2.5% of the draws → worse than your usual; at or above, in
fewer than 2.5% → better than your usual; otherwise no clear difference
(also when the group is the whole usual). Every judgement starts again from
the same seed, so the same thought on the same table always gets the same
light. The light speaks about your past, never about what to do.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .schema import NoteFields

LOOK_HORIZONS = (1, 7, 30, 90, 120)  # the score columns page 3 and `look` read; `mirror` keeps 7, 30, 90
LIGHT_DAYS = {"intraday": 1, "days": 7, "weeks": 30, "months": 90, "years": 120, "unstated": 30}


def light_days(now: NoteFields) -> int:
    """How many days on the light looks, from the horizon the thought states."""
    return LIGHT_DAYS.get(now.value_of("horizon"), LIGHT_DAYS["unstated"])


def horizon_said(now: NoteFields) -> str | None:
    """The horizon the thought states, or None when it states none."""
    value = now.value_of("horizon")
    return None if value == "unstated" else value


# ---------------------------------------------------------------- the usual and the light

WORSE, BETTER, NO_DIFFERENCE, TOO_FEW = "worse", "better", "no_difference", "too_few"
LEVELS = (WORSE, BETTER, NO_DIFFERENCE, TOO_FEW)  # ``i18n`` holds each level's fixed wording: verdict.level.<level>
KINDS = ("buy", "sell")
MIN_DUE = 5  # fewer similar ones due than this: too few to judge
DRAWS = 2000
TAIL = 0.025  # each side; so on a book without habits a light comes on by chance about once in twenty looks
SEED = 20260923


@dataclass
class Usual:
    due: int
    right: int
    mean: float | None  # a fraction; None when nothing is due


@dataclass
class Light:
    kind: str  # "buy" or "sell"
    days: int
    level: str  # one of LEVELS
    group_due: int
    group_right: int
    usual: Usual
    p_worse: float | None = None  # share of draws at or below the group; None when nothing was drawn
    p_better: float | None = None  # share of draws at or above the group
    draws: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=int))  # right ones in each draw


def usual_of(scores) -> Usual:
    values = pd.Series(scores, dtype=float).dropna()
    if values.empty:
        return Usual(due=0, right=0, mean=None)
    return Usual(due=int(len(values)), right=int((values > 0).sum()), mean=float(values.mean()))


def judge(group_scores, usual_scores, kind: str = "buy", days: int = 30) -> Light:
    """The light for one type: the group's due scores against the usual's (the group is part of the usual)."""
    group = pd.Series(group_scores, dtype=float).dropna().to_numpy()
    usual_values = pd.Series(usual_scores, dtype=float).dropna().to_numpy()
    usual = usual_of(usual_values)
    k, n = len(group), len(usual_values)
    group_right = int((group > 0).sum())
    light = Light(kind=kind, days=days, level=NO_DIFFERENCE, group_due=k, group_right=group_right, usual=usual)
    if k < MIN_DUE:
        light.level = TOO_FEW
        return light
    if k >= n:  # the group is the whole usual: nothing to compare it with
        return light
    rng = np.random.default_rng(SEED)
    right = usual_values > 0
    draws = np.fromiter((int(right[rng.choice(n, size=k, replace=False)].sum()) for _ in range(DRAWS)), dtype=int, count=DRAWS)
    light.draws = draws
    light.p_worse = float((draws <= group_right).mean())
    light.p_better = float((draws >= group_right).mean())
    if light.p_worse < TAIL:
        light.level = WORSE
    elif light.p_better < TAIL:
        light.level = BETTER
    return light


def main_kind(now: NoteFields, similar: dict[str, int]) -> str:
    """Which type's light is the main one: the thought's intent (buy or add → buy; sell or reduce → sell);
    otherwise its expectation (up → buy; down → sell); otherwise the type with more similar ones, buy on a tie."""
    intent = now.value_of("intent")
    if intent in ("buy", "add"):
        return "buy"
    if intent in ("sell", "reduce"):
        return "sell"
    expectation = now.value_of("expectation")
    if expectation == "up":
        return "buy"
    if expectation == "down":
        return "sell"
    return "sell" if similar.get("sell", 0) > similar.get("buy", 0) else "buy"


def lights_for(matched: pd.DataFrame, table: pd.DataFrame, days: int) -> dict[str, Light]:
    """One light per type: the similar ones of that type against every decision of that type in the table."""
    column = f"score_{days}d"
    lights = {}
    for kind in KINDS:
        if column not in table:
            lights[kind] = judge([], [], kind, days)
            continue
        group = matched.loc[matched["type"] == kind, column] if not matched.empty else []
        lights[kind] = judge(group, table.loc[table["type"] == kind, column], kind, days)
    return lights
