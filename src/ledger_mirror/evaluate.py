"""Score extracted fields against intended labels.

Three numbers per run, as the contract asks: accuracy on the gold pairs,
the number of *wrong* fields (a value that is neither in the allowed list
nor ``unstated`` — saying something false is worse than saying nothing),
and, reported elsewhere, seconds per note. The keyword fields (certainty,
self_control) are scored in a separate block and never enter the
multi-agent-vs-baseline comparison.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .schema import ALL_FIELDS, KEYWORD_FIELDS, STATED_FIELDS, NoteFields


def load_gold(path: str | Path) -> dict[str, dict[str, list]]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {k: v for k, v in raw.items() if not k.startswith("_")}


@dataclass
class Score:
    checked: int = 0
    correct: int = 0
    wrong: int = 0  # stated a value outside the allowed list
    per_field: dict[str, list[int]] = field(default_factory=dict)  # name -> [correct, checked, wrong]
    misses: list[tuple[str, str, object, list]] = field(default_factory=list)

    @property
    def accuracy(self) -> float:
        return self.correct / self.checked if self.checked else 0.0

    def report(self) -> str:
        lines = [
            f"Gold pairs checked: {self.checked}, correct: {self.correct}, accuracy: {self.accuracy:.1%}, "
            f"wrong (stated but not allowed): {self.wrong}"
        ]
        for name, (correct, checked, wrong) in sorted(self.per_field.items()):
            lines.append(f"  {name:<13} {correct:>3}/{checked:<3} {correct / checked if checked else 0:.0%}   wrong {wrong}")
        return "\n".join(lines)


def score(fields_by_id: dict[str, NoteFields], gold: dict[str, dict[str, list]], names: tuple[str, ...] = STATED_FIELDS) -> Score:
    """Score only the fields in ``names`` (model fields by default; pass KEYWORD_FIELDS for the other block)."""
    result = Score()
    for trade_id, expected in gold.items():
        fields = fields_by_id.get(trade_id)
        if fields is None:
            continue
        for name, allowed in expected.items():
            if name not in names or name not in ALL_FIELDS:
                continue
            actual = fields.value_of(name)
            ok = actual in allowed
            is_wrong = not ok and actual != "unstated"
            result.checked += 1
            result.correct += int(ok)
            result.wrong += int(is_wrong)
            entry = result.per_field.setdefault(name, [0, 0, 0])
            entry[0] += int(ok)
            entry[1] += 1
            entry[2] += int(is_wrong)
            if not ok:
                result.misses.append((trade_id, name, actual, allowed))
    return result


def score_keywords(fields_by_id: dict[str, NoteFields], gold: dict[str, dict[str, list]]) -> Score:
    return score(fields_by_id, gold, names=KEYWORD_FIELDS)


def filled_counts(fields_by_id: dict[str, NoteFields], names: tuple[str, ...] = ALL_FIELDS) -> dict[str, tuple[int, int]]:
    """Per field: (stated, unstated) over every note — for fields with no answer key."""
    counts: dict[str, tuple[int, int]] = {}
    for name in names:
        stated = sum(1 for f in fields_by_id.values() if f.value_of(name) != "unstated")
        counts[name] = (stated, len(fields_by_id) - stated)
    return counts


def stated_count(fields: NoteFields) -> int:
    return len(fields.stated_fields())
