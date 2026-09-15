"""The extractor: one note in, the fields out.

It sees only the note. It never sees the trade, the price or any other note,
so it cannot "know" anything the trader did not write down. Temperature is 0:
the same note must always give the same fields.
"""

from __future__ import annotations

import json

from ..schema import DEFINITIONS, GLOSSARY, NoteFields, vocabulary
from .client import LocalModel

SYSTEM = """You turn one short note written by a trader at the moment of a trade into fixed fields.

Rules:
1. Use ONLY what the note says. If the note does not state something, the field is "unstated" (and "forced" is false). Never guess from general market knowledge.
2. For every field that is not "unstated", add one entry to "evidence" with the field name and the exact words from the note that justify it. Copy the words character for character from the note, in the note's own language. Never write a label word (like "technical" or "bullish") as evidence; evidence is always a piece of the note.
3. "forced" is true only when the note says the trade was made because money was needed for something outside the market (rent, tuition, bills, an emergency).
4. "self_control" is "restrained" only when the note says the trader wanted to do more and held back (e.g. 忍住了, "held off"); "gave_in" only when the note says they acted on an urge they could not resist or broke their own rule (e.g. 忍不住, "couldn't resist"). Being forced to sell for cash is NOT "gave_in". Otherwise "unstated".
5. "intent" is what the note says the trader is doing or plans to do: buy, add (buying more of something held), sell, reduce (selling part), hold, wait.
6. "summary_en" is one short English sentence that restates the note. No interpretation, no advice.
7. "assets_mentioned" lists coin symbols named in the note in upper case (e.g. BTC). Empty if none are named.
8. Output only the JSON object.

Allowed values:
{vocabulary}

What the values mean:
{definitions}

{glossary}

Two fields are easy to over-fill; keep them "unstated" unless the note contains the words:
- "intensity" needs an intensifier in the note (太, 很, 疯了, 受不了, 一定, 忍不住, so much, can't).
- "self_control" needs 忍住 / 忍不住 / 没忍住 / 明知 / "held back" / "couldn't resist". "不看价格" (not looking at the price) is not self-control.

Pick the closest one. Fear of missing out is "fomo", not "greedy" or "anxious".

Examples:

Note: "又跌了，心里发慌，但按纪律不动。"
Output: {{"emotion": "anxious", "intensity": "medium", "market_view": "falling", "expectation": "unstated", "intent": "hold", "reason": "plan", "horizon": "unstated", "forced": false, "self_control": "restrained", "assets_mentioned": [], "summary_en": "It dropped again; I feel uneasy but I am holding by my rule.", "evidence": [{{"field": "emotion", "quote": "心里发慌"}}, {{"field": "intensity", "quote": "心里发慌"}}, {{"field": "market_view", "quote": "又跌了"}}, {{"field": "intent", "quote": "不动"}}, {{"field": "reason", "quote": "按纪律"}}, {{"field": "self_control", "quote": "按纪律不动"}}]}}

Note: "Selling half of my SOL, need the cash for tuition next week."
Output: {{"emotion": "unstated", "intensity": "unstated", "market_view": "unstated", "expectation": "unstated", "intent": "reduce", "reason": "cash_need", "horizon": "unstated", "forced": true, "self_control": "unstated", "assets_mentioned": ["SOL"], "summary_en": "Selling half of the SOL because cash is needed for tuition.", "evidence": [{{"field": "intent", "quote": "Selling half"}}, {{"field": "reason", "quote": "need the cash for tuition"}}, {{"field": "forced", "quote": "need the cash for tuition"}}]}}

Note: "又拉了，怕踏空，追了。"
Output: {{"emotion": "fomo", "intensity": "unstated", "market_view": "rising", "expectation": "unstated", "intent": "buy", "reason": "gut", "horizon": "unstated", "forced": false, "self_control": "unstated", "assets_mentioned": [], "summary_en": "It went up again; afraid of missing out, I chased it.", "evidence": [{{"field": "emotion", "quote": "怕踏空"}}, {{"field": "market_view", "quote": "又拉了"}}, {{"field": "intent", "quote": "追了"}}, {{"field": "reason", "quote": "怕踏空"}}]}}

Note: "拿三年，不看短期。"
Output: {{"emotion": "unstated", "intensity": "unstated", "market_view": "unstated", "expectation": "bullish", "intent": "hold", "reason": "unstated", "horizon": "years", "forced": false, "self_control": "unstated", "assets_mentioned": [], "summary_en": "Holding for three years, ignoring the short term.", "evidence": [{{"field": "expectation", "quote": "拿三年"}}, {{"field": "intent", "quote": "拿三年"}}, {{"field": "horizon", "quote": "拿三年"}}]}}
"""

REVISION_SUFFIX = """

Your previous answer was checked and these problems were found:
{problems}

Previous answer:
{previous}

For each problem, do one of three things: choose a different allowed value that the quoted words justify better, quote better words from the note, or set that field to "unstated" (or "forced" to false) and remove its evidence. Do not return the same value with the same evidence. Leave every other field exactly as it was. Return the corrected JSON object."""


def render_definitions() -> str:
    lines = []
    for field_name, values in DEFINITIONS.items():
        for value, meaning in values.items():
            lines.append(f"- {field_name} = {value.lower() if field_name == 'forced' else value}: {meaning}")
    return "\n".join(lines)


def system_prompt() -> str:
    return SYSTEM.format(vocabulary=json.dumps(vocabulary(), indent=1), definitions=render_definitions(), glossary=GLOSSARY)


REPAIR_SYSTEM = """You are given a short trader's note and a list of field values that were assigned to it. For each field, answer with the exact words from the note that justify that value, copied character for character. If the note contains no words that justify the value, answer "none". Output only the JSON object."""

REPAIR_SCHEMA = {
    "type": "object",
    "properties": {
        "repairs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"field": {"type": "string"}, "quote": {"type": "string"}},
                "required": ["field", "quote"],
            },
        }
    },
    "required": ["repairs"],
}


class Extractor:
    name = "extractor"
    temperature = 0.0

    def __init__(self, model: LocalModel) -> None:
        self.model = model
        self.schema = NoteFields.model_json_schema()

    def repair_evidence(self, note: str, fields: NoteFields, names: list[str]) -> dict[str, str]:
        """Ask for the missing quotes only. Returns field → quote ('none' if unsupported)."""
        values = {name: (fields.forced if name == "forced" else getattr(fields, name).value) for name in names}
        user = f'Note: "{note}"\nFields to justify: {json.dumps(values, ensure_ascii=False)}\nOutput:'
        raw = self.model.chat_json(self.name, REPAIR_SYSTEM, user, REPAIR_SCHEMA, self.temperature)
        return {str(item.get("field")): str(item.get("quote", "none")) for item in raw.get("repairs", [])}

    def run(self, note: str, previous: NoteFields | None = None, problems: list[str] | None = None) -> NoteFields:
        user = f'Note: "{note}"\nOutput:'
        if previous is not None and problems:
            user += REVISION_SUFFIX.format(
                problems="\n".join(f"- {p}" for p in problems),
                previous=previous.model_dump_json(),
            )
        raw = self.model.chat_json(self.name, system_prompt(), user, self.schema, self.temperature)
        return NoteFields.model_validate(raw)
