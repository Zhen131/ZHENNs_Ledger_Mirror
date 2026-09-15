"""Score extracted fields against intended labels."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .schema import NoteFields, STATED_FIELDS


def load_gold(path: str | Path) -> dict[str, dict[str, list]]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {k: v for k, v in raw.items() if not k.startswith("_")}


@dataclass
class Score:
    checked: int = 0
    correct: int = 0
    per_field: dict[str, list[int]] = field(default_factory=dict)  # name -> [correct, checked]
    misses: list[tuple[str, str, object, list]] = field(default_factory=list)

    @property
    def accuracy(self) -> float:
        return self.correct / self.checked if self.checked else 0.0

    def report(self) -> str:
        lines = [f"Gold pairs checked: {self.checked}, correct: {self.correct}, accuracy: {self.accuracy:.1%}"]
        for name, (correct, checked) in sorted(self.per_field.items()):
            lines.append(f"  {name:<13} {correct:>3}/{checked:<3} {correct / checked if checked else 0:.0%}")
        return "\n".join(lines)


def score(fields_by_id: dict[str, NoteFields], gold: dict[str, dict[str, list]]) -> Score:
    result = Score()
    for trade_id, expected in gold.items():
        fields = fields_by_id.get(trade_id)
        if fields is None:
            continue
        for name, allowed in expected.items():
            actual = fields.forced if name == "forced" else getattr(fields, name).value
            ok = actual in allowed
            result.checked += 1
            result.correct += int(ok)
            entry = result.per_field.setdefault(name, [0, 0])
            entry[0] += int(ok)
            entry[1] += 1
            if not ok:
                result.misses.append((trade_id, name, actual, allowed))
    return result


def stated_count(fields: NoteFields) -> int:
    return len(fields.stated_fields())
