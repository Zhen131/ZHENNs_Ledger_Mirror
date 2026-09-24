"""Page 3's state between reruns (53B S-0), without Streamlit so the rules can be tested on a plain dict.

Every click on a Streamlit page reruns the page from the top. A look is
therefore kept in the page's state (``st.session_state``), keyed by the
sentence, the interface language and the backup, and whatever is clicked
afterwards shows it again without asking the model."""

from __future__ import annotations

from collections.abc import Callable, MutableMapping
from dataclasses import dataclass

from .data import LookResult, Moment, Moments
from .kline import default_asset

RESULTS_KEY = "look_results"  # session state: (sentence, language, backup) → LookResult
SHOWN_KEY = "look_shown"  # session state: the key of the look on screen
THOUGHT_KEY = "look_thought"  # the text area; keyed, so a language switch keeps what was typed


def remembered_look(state: MutableMapping, thought: str, pressed: bool, language: str, backup: str, compute: Callable[[], object]):
    """The look to show on this run, or None. Pressing computes a sentence not seen before in this language
    and remembers it; pressing again on the same sentence reuses it. Without a press the last look stays —
    also when the box is cleared — and a language switch shows the same sentence's look in the new language
    when there is one (none is computed without a press). An error is shown once and not remembered."""
    results = state.setdefault(RESULTS_KEY, {})
    if pressed:
        key = ((thought or "").strip(), language, backup)
        if key not in results:
            result = compute()
            if not isinstance(result, LookResult):
                return result
            results[key] = result
        state[SHOWN_KEY] = key
        return results[key]
    shown = state.get(SHOWN_KEY)
    if shown is None:
        return None
    here = (shown[0], language, backup)
    if here not in results:
        return None
    state[SHOWN_KEY] = here
    return results[here]


# ---------------------------------------------------------------- the horizon picked on page 3 (56B S-2)

HORIZON_KEY = "look_horizon"  # session state: (sentence, backup) → the horizon picked for that sentence's look


def picked_days(state: MutableMapping, shown: tuple, default: int) -> int:
    """The horizon to show for the look on screen: the one picked for its sentence and backup — whatever the
    language, so a language switch keeps it — or the look's own when none was picked (a new sentence starts there)."""
    return state.get(HORIZON_KEY, {}).get((shown[0], shown[2]), default)


def pick_days(state: MutableMapping, shown: tuple, days: int) -> None:
    state.setdefault(HORIZON_KEY, {})[(shown[0], shown[2])] = days


# ---------------------------------------------------------------- the K-line chart and the list (53B S-3, S-4)

CHART_KEY = "kline_state"  # session state: the ChartState of the look on screen
OVERVIEW, AROUND = "overview", "around"
LISTS = ("trades", "journal")


@dataclass
class ChartState:
    """What the chart shows for one look: which asset, overview or around one moment, which moment.
    Every click changes only this; the look itself is never recomputed. ``nonce`` is part of the lists'
    widget keys: bumping it clears a row picked earlier, so the same row can be picked again."""

    look: tuple  # the key of the look this state belongs to
    asset: str | None = None
    mode: str = OVERVIEW
    focus: tuple[str, str] | None = None  # (list, moment id)
    nonce: int = 0

    def pick_asset(self, asset: str | None) -> None:
        """An asset button: that asset's overview. Clicking the chosen button again changes nothing."""
        if asset is None or asset == self.asset:
            return
        self.asset, self.mode, self.focus = asset, OVERVIEW, None
        self.nonce += 1

    def pick_row(self, list_name: str, moment: Moment) -> None:
        """A row of the list: the chart moves to its asset, around it."""
        self.focus, self.asset, self.mode = (list_name, moment.id), moment.asset, AROUND

    def pick_mode(self, mode: str | None, moments: Moments) -> None:
        """The switch. Around with no moment picked yet: the newest similar trade of the asset on screen
        (a diary entry when there is none); with no moment of that asset at all, the overview stays."""
        if mode != AROUND:
            self.back()
            return
        if self.focused(moments) is None or self.focused(moments).asset != self.asset:
            newest = next(((name, m) for name in LISTS for m in listed(moments, name) if m.asset == self.asset), None)
            if newest is None:
                self.mode = OVERVIEW
                return
            self.focus = (newest[0], newest[1].id)
        self.mode = AROUND

    def back(self) -> None:
        """Back to the overview of the same asset; the rows picked are cleared."""
        self.mode = OVERVIEW
        self.nonce += 1

    def focused(self, moments: Moments) -> Moment | None:
        if self.focus is None:
            return None
        name, moment_id = self.focus
        return next((m for m in listed(moments, name) if m.id == moment_id), None)


def listed(moments: Moments, name: str) -> list[Moment]:
    return (moments.trades if name == "trades" else moments.journal) or []


def chart_state(state: MutableMapping, look: tuple, result: LookResult) -> ChartState:
    """The chart's state for the look on screen; a new look starts at the overview of its default asset."""
    current = state.get(CHART_KEY)
    if not isinstance(current, ChartState) or current.look != look:
        moments = result.moments
        every = (moments.trades + (moments.journal or [])) if moments is not None else []
        named = list(getattr(result.fields, "assets_mentioned", None) or [])
        current = ChartState(look=look, asset=default_asset(named, every))
        state[CHART_KEY] = current
    return current

