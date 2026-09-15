"""The checker: does the evidence really say that?

Two layers. The first is plain code and exact: every quoted piece of evidence
must appear verbatim in the note, and every stated field must have evidence.
The second is a second model call with its own instruction: given the note
and the fields, does each quoted evidence actually support the value chosen?
Anything the checker rejects goes back to the extractor with the list of
problems. That loop is the whole point of having two agents.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from ..schema import GLOSSARY, NoteFields, definition
from .client import LocalModel

FIELD_SYSTEM = """You audit one field of a short trader's note. You are told the note, the field, the value that was chosen, what that value means, and the words from the note that were quoted as evidence.

Your job is to catch invention, not to demand precision. Answer true when a careful reader of the quoted words would reasonably land on that value (the closest allowed value is good enough). Answer false only when the quoted words give no basis for the value, or when the value contradicts what the note says, or when the value could only come from knowledge outside the note (what the market did, what usually happens).

""" + GLOSSARY + """

Output only a JSON object: {"supported": true or false, "reason": "<one short line>"}"""

FIELD_SCHEMA = {
    "type": "object",
    "properties": {"supported": {"type": "boolean"}, "reason": {"type": "string"}},
    "required": ["supported", "reason"],
}


@dataclass
class CheckResult:
    verdict: str
    problems: list[str] = field(default_factory=list)
    exact_problems: list[str] = field(default_factory=list)

    @property
    def accepted(self) -> bool:
        return self.verdict == "accept"


def _normalize(text: str) -> str:
    return re.sub(r"\s+", "", text).lower()


def quote_in_note(note: str, quote: str) -> bool:
    return bool(quote) and _normalize(quote) not in ("", "none") and _normalize(quote) in _normalize(note)


def unsupported_fields(note: str, fields: NoteFields) -> list[str]:
    """Stated fields whose evidence is missing or not found verbatim in the note."""
    return [name for name in fields.stated_fields() if not quote_in_note(note, fields.evidence_for(name) or "")]


def exact_check(note: str, fields: NoteFields) -> list[str]:
    """Problems that need no model: missing or fabricated evidence."""
    problems: list[str] = []
    stated = fields.stated_fields()
    for name in stated:
        quote = fields.evidence_for(name)
        if not quote:
            problems.append(f"{name}: value is stated but no evidence was quoted")
        elif not quote_in_note(note, quote):
            problems.append(f"{name}: evidence {quote!r} does not appear in the note")
    for item in fields.evidence:
        if item.field.value not in stated:
            problems.append(f"{item.field.value}: evidence given but value is unstated")
    for symbol in fields.assets_mentioned:
        if symbol.lower() not in note.lower():
            problems.append(f"assets_mentioned: {symbol!r} is not named in the note")
    if not fields.summary_en.strip():
        problems.append("summary_en: empty")
    return problems


class Checker:
    name = "checker"
    temperature = 0.0

    def __init__(self, model: LocalModel) -> None:
        self.model = model

    def run(self, note: str, fields: NoteFields) -> CheckResult:
        exact = exact_check(note, fields)
        if exact:
            return CheckResult(verdict="revise", problems=list(exact), exact_problems=exact)
        problems: list[str] = []
        for name in fields.stated_fields():
            value = fields.forced if name == "forced" else getattr(fields, name).value
            quote = fields.evidence_for(name) or ""
            user = (
                f'Note: "{note}"\n'
                f'Field: {name}\nChosen value: {str(value).lower()}\nMeaning of that value: {definition(name, value)}\n'
                f'Quoted evidence: "{quote}"\n'
            )
            raw = self.model.chat_json(self.name, FIELD_SYSTEM, user, FIELD_SCHEMA, self.temperature)
            if not bool(raw.get("supported", False)):
                problems.append(
                    f"{name}: {raw.get('reason', 'evidence does not justify the value')} "
                    f"(the value '{str(value).lower()}' means: {definition(name, value)})"
                )
        return CheckResult(verdict="accept" if not problems else "revise", problems=problems)
