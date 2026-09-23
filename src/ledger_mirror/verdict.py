"""The light on page 3: how far ahead it looks.

The light looks as far ahead as the thought itself says. The extractor
already fills ``horizon``; each value picks one of the scored horizons
(50A D-4, 52B S-1):

| horizon  | intraday | days | weeks | months | years | unstated |
| light at | 1 day    | 7    | 30    | 90     | 120   | 30       |

120 days is the longest horizon the scores reach. The look table therefore
carries five score columns (``LOOK_HORIZONS``); the fact sheet keeps its
7, 30 and 90 day lines and gains one more when the light looks at 1 or 120
days. Everything here is arithmetic on columns that already exist.
"""

from __future__ import annotations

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
