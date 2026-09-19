"""The extractor: one note in, the six model fields out.

It sees only the note. It never sees the trade, the price or any other note,
so it cannot "know" anything the trader did not write down. Temperature is 0:
the same note must always give the same fields. The two keyword fields
(certainty, self_control) are not its business; ``keywords.py`` fills them.
"""

from __future__ import annotations

import json

from ..schema import DEFINITIONS, GLOSSARY, STATED_FIELDS, ModelOutput, NoteFields, vocabulary
from .client import LocalModel

SYSTEM = """You turn one short note written by a trader at the moment of a trade into six fixed fields.

Rules:
1. Use ONLY what the note says. If the note does not state something, the field is "unstated". Never guess from general market knowledge, and never infer a feeling from an action alone.
2. For every field that is not "unstated", add one entry to "evidence" with the field name and the exact words from the note that justify it. Copy the words character for character from the note, in the note's own language. Never write a label word (like "technical" or "positive") as evidence; evidence is always a piece of the note.
3. "valence" is the attitude in the words: saying 喜欢 / 看好 / 还好 / 还能涨 / like / bullish on it is "positive"; 慌 / 受不了 / 不信 / 后悔 / afraid / can't take it is "negative"; naming a feeling that is neither, or saying one is calm or indifferent, is "neutral"; a note that only states facts or actions with no attitude is "unstated".
4. "arousal" is how worked up the words are: 忍不住 / 慌了 / 追 / 疯了 / 受不了 / can't resist / panic is "activated"; 平静 / 按纪律 / 慢慢 / 不急 / deliberate is "calm"; otherwise "unstated".
5. "expectation" is only what the note says about where the price will go: up, down, or unsure (看不懂, don't know). Otherwise "unstated".
6. "intent" is what the note says the trader is doing or plans to do: buy, add (buying more of something held), sell (all), reduce (part), hold, wait.
7. "reason" is why, as stated: plan (a rule or schedule), news (news, fundamentals, on-chain data, ETFs), technical (levels, breakouts, charts), social (other people, groups, social media), gut (a feeling or impulse), cash_need (money needed outside the market).
8. "horizon" is how long the trader means to hold, only when stated.
9. "summary_en" is one short English sentence that restates the note. No interpretation, no advice.
10. "assets_mentioned" lists coin symbols named in the note in upper case (e.g. BTC). Empty if none are named.
11. Output only the JSON object.

Allowed values:
{vocabulary}

What the values mean:
{definitions}

{glossary}

Examples:

Note: "又跌了，心里发慌，但按纪律不动。"
Output: {{"valence": "negative", "arousal": "activated", "expectation": "unstated", "intent": "hold", "reason": "plan", "horizon": "unstated", "assets_mentioned": [], "summary_en": "It dropped again; I feel uneasy but I am holding by my rule.", "evidence": [{{"field": "valence", "quote": "心里发慌"}}, {{"field": "arousal", "quote": "心里发慌"}}, {{"field": "intent", "quote": "不动"}}, {{"field": "reason", "quote": "按纪律"}}]}}

Note: "Selling half of my SOL, need the cash for tuition next week."
Output: {{"valence": "unstated", "arousal": "unstated", "expectation": "unstated", "intent": "reduce", "reason": "cash_need", "horizon": "unstated", "assets_mentioned": ["SOL"], "summary_en": "Selling half of the SOL because cash is needed for tuition.", "evidence": [{{"field": "intent", "quote": "Selling half"}}, {{"field": "reason", "quote": "need the cash for tuition"}}]}}

Note: "又拉了，怕踏空，追了。"
Output: {{"valence": "positive", "arousal": "activated", "expectation": "unstated", "intent": "buy", "reason": "gut", "horizon": "unstated", "assets_mentioned": [], "summary_en": "It went up again; afraid of missing out, I chased it.", "evidence": [{{"field": "valence", "quote": "怕踏空"}}, {{"field": "arousal", "quote": "追了"}}, {{"field": "intent", "quote": "追了"}}, {{"field": "reason", "quote": "怕踏空"}}]}}

Note: "基本面没变，长期看好，跌了正好加仓。"
Output: {{"valence": "positive", "arousal": "unstated", "expectation": "up", "intent": "add", "reason": "news", "horizon": "years", "assets_mentioned": [], "summary_en": "Fundamentals unchanged, bullish long term, adding on the dip.", "evidence": [{{"field": "valence", "quote": "看好"}}, {{"field": "expectation", "quote": "长期看好"}}, {{"field": "intent", "quote": "加仓"}}, {{"field": "reason", "quote": "基本面没变"}}, {{"field": "horizon", "quote": "长期"}}]}}

Note: "按计划定投，不看价格。"
Output: {{"valence": "unstated", "arousal": "calm", "expectation": "unstated", "intent": "buy", "reason": "plan", "horizon": "unstated", "assets_mentioned": [], "summary_en": "Regular scheduled buy, not looking at the price.", "evidence": [{{"field": "arousal", "quote": "不看价格"}}, {{"field": "intent", "quote": "定投"}}, {{"field": "reason", "quote": "按计划"}}]}}
"""

REVISION_SUFFIX = """

Your previous answer was checked and these problems were found:
{problems}

Previous answer:
{previous}

For each problem, do one of three things: choose a different allowed value that the quoted words justify better, quote better words from the note, or set that field to "unstated" and remove its evidence. Do not return the same value with the same evidence. Leave every other field exactly as it was. Return the corrected JSON object."""


def render_definitions() -> str:
    lines = []
    for field_name in STATED_FIELDS:
        for value, meaning in DEFINITIONS[field_name].items():
            lines.append(f"- {field_name} = {value}: {meaning}")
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


def _model_view(fields: NoteFields) -> ModelOutput:
    """The six model fields of a NoteFields, for showing the model its previous answer."""
    data = fields.model_dump()
    data["evidence"] = [e for e in data["evidence"] if e["field"] in STATED_FIELDS]
    return ModelOutput.model_validate({k: v for k, v in data.items() if k in ModelOutput.model_fields})


class Extractor:
    name = "extractor"
    temperature = 0.0

    def __init__(self, model: LocalModel) -> None:
        self.model = model
        self.schema = ModelOutput.model_json_schema()

    def repair_evidence(self, note: str, fields: NoteFields, names: list[str]) -> dict[str, str]:
        """Ask for the missing quotes only. Returns field → quote ('none' if unsupported)."""
        values = {name: fields.value_of(name) for name in names}
        user = f'Note: "{note}"\nFields to justify: {json.dumps(values, ensure_ascii=False)}\nOutput:'
        raw = self.model.chat_json(self.name, REPAIR_SYSTEM, user, REPAIR_SCHEMA, self.temperature)
        return {str(item.get("field")): str(item.get("quote", "none")) for item in raw.get("repairs", [])}

    def run(self, note: str, previous: NoteFields | None = None, problems: list[str] | None = None) -> NoteFields:
        user = f'Note: "{note}"\nOutput:'
        if previous is not None and problems:
            user += REVISION_SUFFIX.format(
                problems="\n".join(f"- {p}" for p in problems),
                previous=_model_view(previous).model_dump_json(),
            )
        raw = self.model.chat_json(self.name, system_prompt(), user, self.schema, self.temperature)
        return NoteFields.from_model(ModelOutput.model_validate(raw))
