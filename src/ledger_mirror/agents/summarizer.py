"""The summarizer: a fact sheet in, one short paragraph out.

It never sees the notes or the trades — only the counts and averages the
arithmetic produced. That is what keeps it from advising: it has nothing to
advise with. A deterministic guard rejects any output that slips into
"you should"; the fallback is a template built from the same facts.
"""

from __future__ import annotations

import re

from .client import LocalModel

DISCLAIMER = "This is a summary of your own past records, not investment advice."

SYSTEM = """You write a short mirror for a trader: a few plain sentences that restate the facts you are given about their own past decisions. Rules:
1. Use only the numbers and words in the fact sheet. Add nothing.
2. Never tell the trader what to do. No "should", "consider", "recommend", "advice", "better to", "avoid", "wait for", "good time", "bad time". Do not use the words "buy" or "sell" as suggestions; past-tense statements of what they did are fine.
3. Speak to the trader as "you". Keep it to 3–5 sentences. No headings, no bullet points.
4. If the fact sheet says there are no similar past moments, say so in one sentence.
5. End without any closing advice or encouragement."""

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

    def run(self, fact_sheet: str, fallback: str) -> tuple[str, str]:
        """Returns (paragraph, source) where source is 'model' or 'template'."""
        user = f"Fact sheet:\n{fact_sheet}\n\nWrite the mirror."
        text = self.model.chat_text(self.name, SYSTEM, user, self.temperature).strip()
        if violates(text):
            retry = user + "\n\nYour previous draft contained advice words (" + ", ".join(violates(text)) + "). Rewrite it with facts only."
            text = self.model.chat_text(self.name, SYSTEM, retry, 0.0).strip()
        if violates(text) or not text:
            return f"{fallback}\n\n{DISCLAIMER}", "template"
        return f"{text}\n\n{DISCLAIMER}", "model"
