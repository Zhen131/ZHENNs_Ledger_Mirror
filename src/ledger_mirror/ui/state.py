"""Page 3's state between reruns (53B S-0), without Streamlit so the rules can be tested on a plain dict.

Every click on a Streamlit page reruns the page from the top. A look is
therefore kept in the page's state (``st.session_state``), keyed by the
sentence, the interface language and the backup, and whatever is clicked
afterwards shows it again without asking the model."""

from __future__ import annotations

from collections.abc import Callable, MutableMapping

from .data import LookResult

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
