"""The baseline the course asks for: one prompt, one ordinary chat call.

Same task, same allowed values, but no system instruction, no examples, no
evidence, no checker and no second chance. Whatever comes back is the answer.
"""

from __future__ import annotations

import json

from ..schema import NoteFields, vocabulary
from .client import LocalModel

PROMPT = """Here is a note a trader wrote at the moment of a trade:

"{note}"

Turn it into a JSON object with exactly one value per field, chosen from these allowed values (use "unstated" when the note does not say; "forced" is true or false; "assets_mentioned" is a list of coin symbols; "summary_en" is one English sentence):
{vocabulary}

Return only the JSON object, one string value per field."""


class Baseline:
    name = "baseline"
    temperature = 0.0

    def __init__(self, model: LocalModel) -> None:
        self.model = model

    def run(self, note: str) -> NoteFields:
        user = PROMPT.format(note=note, vocabulary=json.dumps(vocabulary(), indent=1))
        raw = self.model.chat_json(self.name, "", user, None, self.temperature)
        cleaned = {k: v for k, v in raw.items() if k in NoteFields.model_fields and k != "evidence"}
        for name, allowed in vocabulary().items():
            value = cleaned.get(name)
            if isinstance(value, list):  # the model sometimes echoes the option list; take its first real pick
                picks = [v for v in value if v in allowed and v != "unstated"]
                value = picks[0] if picks else "unstated"
            if isinstance(value, str):
                value = value.strip().lower()
            cleaned[name] = value if value in allowed else "unstated"
        if not isinstance(cleaned.get("forced"), bool):
            cleaned["forced"] = False
        if not isinstance(cleaned.get("assets_mentioned"), list):
            cleaned["assets_mentioned"] = []
        cleaned["summary_en"] = str(cleaned.get("summary_en", ""))
        return NoteFields.model_validate(cleaned)
