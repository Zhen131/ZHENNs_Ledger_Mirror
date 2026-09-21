"""The summarizer: a fact sheet in, one short paragraph out.

It never sees the notes or the trades — only the counts and averages the
arithmetic produced. That is what keeps it from advising: it has nothing to
advise with. A deterministic guard rejects any output that slips into
"you should"; the fallback is a template built from the same facts.
"""

from __future__ import annotations

import re

from ..i18n import DEFAULT_LANGUAGE, text
from .client import LocalModel

DISCLAIMER = "This is a summary of your own past records, not investment advice."


def disclaimer(language: str = DEFAULT_LANGUAGE) -> str:
    """The closing sentence in the interface language; in English it is ``DISCLAIMER`` (a test holds the two together)."""
    return text(language, "look.disclaimer")

SYSTEM = """You write a short mirror for a trader: a few plain sentences that restate the facts you are given about their own past decisions. Rules:
1. Use only the numbers and words in the fact sheet. Add nothing.
2. Never tell the trader what to do. No "should", "consider", "recommend", "advice", "better to", "avoid", "wait for", "good time", "bad time". Do not use the words "buy" or "sell" as suggestions; past-tense statements of what they did are fine.
3. Speak to the trader as "you". Keep it to 3–5 sentences. No headings, no bullet points.
4. If the fact sheet says there are no similar past moments, say so in one sentence.
5. End without any closing advice or encouragement."""

# Appended to the user message when the interface is not in English. The fact
# sheet the model reads stays English; only the language it answers in changes.
WRITE_IN = {
    "zh-CN": "Write the mirror in Simplified Chinese (简体中文). Keep every number, sign, percentage and date exactly as it appears in the fact sheet. Do not add a disclaimer; one is appended for you.",
}

FORBIDDEN = re.compile(
    r"\b(you should|should|consider|recommend|advice|advise|better to|avoid|wait for|good time|bad time|"
    r"you could buy|you could sell|time to buy|time to sell|now is)\b"
    r"|建议|应该|不妨|最好|可以考虑|值得|不要买|不要卖|该买|该卖|入场|离场|抄底|逃顶",
    re.IGNORECASE,
)


def violates(text: str) -> list[str]:
    return sorted({m.group(0).lower() for m in FORBIDDEN.finditer(text)})


class Summarizer:
    name = "summarizer"
    temperature = 0.3

    def __init__(self, model: LocalModel) -> None:
        self.model = model

    def run(self, fact_sheet: str, fallback: str, language: str = DEFAULT_LANGUAGE) -> tuple[str, str]:
        """Returns (paragraph, source) where source is 'model' or 'template'.
        ``language`` picks the language the model writes in and the closing disclaimer; the fact sheet is always English."""
        user = f"Fact sheet:\n{fact_sheet}\n\nWrite the mirror."
        if language in WRITE_IN:
            user += f"\n\n{WRITE_IN[language]}"
        draft = self.model.chat_text(self.name, SYSTEM, user, self.temperature).strip()
        if violates(draft):
            retry = user + "\n\nYour previous draft contained advice words (" + ", ".join(violates(draft)) + "). Rewrite it with facts only."
            draft = self.model.chat_text(self.name, SYSTEM, retry, 0.0).strip()
        closing = disclaimer(language)
        if violates(draft) or not draft:
            return f"{fallback}\n\n{closing}", "template"
        return f"{draft}\n\n{closing}", "model"
