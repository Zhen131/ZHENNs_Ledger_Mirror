"""Extractor ⇄ checker loop, one note at a time; the keyword fields are filled by code at the end."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..keywords import apply_keywords
from ..schema import KEYWORD_FIELDS, NoteFields
from .checker import Checker, CheckResult, quote_in_note, unsupported_fields
from .client import LocalModel
from .extractor import Extractor


@dataclass
class NoteRun:
    note: str
    fields: NoteFields
    rounds: int
    accepted: bool
    history: list[CheckResult] = field(default_factory=list)
    repaired: list[str] = field(default_factory=list)  # fields whose evidence was re-asked
    dropped: list[str] = field(default_factory=list)  # fields set to unstated for lack of evidence


class ExtractionPipeline:
    def __init__(self, model: LocalModel, max_rounds: int = 2) -> None:
        self.extractor = Extractor(model)
        self.checker = Checker(model)
        self.max_rounds = max_rounds

    def settle_evidence(self, note: str, fields: NoteFields, run: NoteRun) -> NoteFields:
        """Make the exact layer pass: re-ask for missing quotes, drop what cannot be quoted."""
        fields = _drop_orphan_evidence(fields)
        missing = unsupported_fields(note, fields)
        if missing:
            run.repaired.extend(missing)
            answers = self.extractor.repair_evidence(note, fields, missing)
            for name in missing:
                quote = answers.get(name, "none")
                if quote_in_note(note, quote):
                    fields = fields.with_evidence(name, quote)
                else:
                    fields = fields.with_field_unstated(name)
                    run.dropped.append(name)
        return fields

    def run(self, note: str) -> NoteRun:
        run = NoteRun(note=note, fields=self.extractor.run(note), rounds=0, accepted=False)
        for round_number in range(1, self.max_rounds + 1):
            run.rounds = round_number
            run.fields = self.settle_evidence(note, run.fields, run)
            check = self.checker.run(note, run.fields)
            run.history.append(check)
            if check.accepted:
                run.accepted = True
                run.fields = apply_keywords(run.fields, note)
                return run
            if round_number == self.max_rounds:
                break
            run.fields = self.extractor.run(note, previous=run.fields, problems=check.problems)
        # Still rejected after the last round: say "unstated" rather than risk a wrong label.
        for problem in run.history[-1].problems:
            name = problem.split(":", 1)[0].strip()
            if name in run.fields.stated_fields():
                run.fields = run.fields.with_field_unstated(name)
                if name not in run.dropped:
                    run.dropped.append(name)
        run.repaired = list(dict.fromkeys(run.repaired))
        run.fields = apply_keywords(run.fields, note)
        return run


def _drop_orphan_evidence(fields: NoteFields) -> NoteFields:
    stated = set(fields.stated_fields()) | set(KEYWORD_FIELDS)
    data = fields.model_dump()
    data["evidence"] = [e for e in data["evidence"] if e["field"] in stated]
    return NoteFields.model_validate(data)
