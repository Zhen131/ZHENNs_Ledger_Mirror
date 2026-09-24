"""The summarizer: a fact sheet in, one short paragraph out.

It never sees the notes or the trades — only the counts and averages the
arithmetic produced. That is what keeps it from advising: it has nothing to
advise with. A deterministic guard rejects any output that slips into
"you should"; the fallback is a template built from the same facts.

Two more guards (52B S-3, the C0-7 that 05D left open): every percentage in
the paragraph must be one the fact sheet states, with the sheet's sign when
the paragraph writes one; and the paragraph may not use the fixed words of a
verdict the sheet does not give (both languages' words are checked). Any of
the three failing: one rewrite with the problems named, then the template.

Two more (55B S-2), against the sheet the model now reads (``Look.model_sheet``,
the light's horizon only): every whole number left once the percentages and the
verdicts' fixed words are taken out must be one the sheet states; and outside
those fixed words no comparison word may stand ("better", "更差", …). They fail
the same way: one rewrite with the problems named, then the template.

Two more (55B 第五节 S-9, the 9-24 patch), since the sheet holds no number and no
diary any more: the paragraph may carry no digit (half- or full-width) and no
percent sign; and no more than three sentences. Every number on page 3 is the
program's — the sentence under the light and the small tables.

One more (55B S-14): the sheet no longer says how far ahead the light looks (the
light's card does), so the paragraph may not say it either, in any words — 第二天,
一个月后, N 天后, the next day, a month later, days later. Same handling.
"""

from __future__ import annotations

import re

from ..i18n import DEFAULT_LANGUAGE, LANGUAGES, TABLES, text
from ..verdict import LEVELS
from .client import LocalModel

DISCLAIMER = "This is a summary of your own past records, not investment advice."


def disclaimer(language: str = DEFAULT_LANGUAGE) -> str:
    """The closing sentence in the interface language; in English it is ``DISCLAIMER`` (a test holds the two together)."""
    return text(language, "look.disclaimer")

SYSTEM = """You write a short mirror for a trader: a few plain sentences that restate the facts you are given about their own past decisions. Rules:
1. Use only the numbers and words in the fact sheet. Add nothing. Write no number at all — no digits, no percentages: the fact sheet gives none, and the page shows every number itself. Do not say how far ahead the light looks, in any words: the fact sheet does not say it, and the page shows it next to the light. Compare only in the fact sheet's verdict words; no comparison words of your own, such as "better", "worse", "higher", "lower", "outperform" or "beat".
2. Never tell the trader what to do. No "should", "consider", "recommend", "advice", "better to", "avoid", "wait for", "good time", "bad time". Do not use the words "buy" or "sell" as suggestions; past-tense statements of what they did are fine.
3. Speak to the trader as "you", the way a friend would say it face to face. Write two sentences, three at most. No headings, no bullet points. First sentence: in plain words, what kind of moment their words were read as — say only the fields the fact sheet lists, each in everyday words; a field the fact sheet does not list, do not mention at all; never write field names such as valence or arousal. These are crypto coins: never call them stocks or shares. Second sentence: in the fact sheet's verdict words, how buys (or sells) like this one compare with their usual.
4. If the fact sheet says there are no similar past moments, say so in one sentence.
5. End without any closing advice or encouragement. Write no opening line and no closing line: no "in summary", "overall", "to sum up", "end of program".
6. If the fact sheet gives a verdict, say it in the fact sheet's exact words; never reach a verdict of your own."""

# Appended to the user message when the interface is not in English. The fact
# sheet the model reads stays English; only the language it answers in changes.
# The Chinese instruction is itself in Chinese: with the English one, the model's
# first draft nearly always ended in a disclaimer of its own ("不构成投资建议"),
# which the guard rightly rejects, so every paragraph on the page was a retry (05D
# C3). It also names the words for best and worst, because "最好" is on the guard's
# list and the model would otherwise pick it on its own (05D P1).
WRITE_IN = {
    "zh-CN": (
        "用简体中文写这面镜子。不要写免责声明，不要写「仅供参考」「不构成投资建议」这类话，结尾那句程序会自己加。"
        "数字、正负号、百分比、日期一律照事实单原样抄写，不要改成中文数字，不要改写日期格式。"
        "best 写成「最高」，worst 写成「最低」；不要用「最好」这个词。"
        "如果事实单给了结论，照原话说，不要自己下结论；结论只有四种说法："
        + "，".join(f"{TABLES['en'][f'verdict.level.{level}']} 写「{TABLES['zh-CN'][f'verdict.level.{level}']}」" for level in LEVELS)
        + "。"
        "写 2 句，最多 3 句，像朋友当面说话，用「你」。"
        "第一句用大白话说这句话被读成了什么样的时刻：只说事实单第一行写到的那几格，每一格说成人话；事实单里没写到的格子，一个字都不要提；不要写 valence、arousal 这种格子名。"
        "这里说的是加密货币，不要说「股票」。"
        "第二句用事实单里那句结论的原话，说像这样的买入（或卖出）和你平时比怎样。"
        "这次事实单里没有数字，你也一个数字都不写，不写百分比。"
        "不要提灯看多久以后的价格，用什么说法都不要提：事实单里没写，页面上灯旁边已经写着。"
        "不要写开头语，不要写结束语，不要写「总之」「综上」「程序结束」这类话。"
        "比较只用上面四种结论说法，不要用「更好」「更差」「高于」「低于」这类词。"
    ),
}

FORBIDDEN = re.compile(
    r"\b(you should|should|consider|recommend|advice|advise|better to|avoid|wait for|good time|bad time|"
    r"you could buy|you could sell|time to buy|time to sell|now is)\b"
    r"|建议|应该|不妨|最好|可以考虑|值得|不要买|不要卖|该买|该卖|入场|离场|抄底|逃顶",
    re.IGNORECASE,
)


def violates(text: str) -> list[str]:
    return sorted({m.group(0).lower() for m in FORBIDDEN.finditer(text)})


# A percentage with the sign written right before it, if any: +2.0%, -12.9%, −3%, 18.5 %, 44.5％.
PERCENT = re.compile(r"([+\-−]?)(\d+(?:\.\d+)?)\s*[%％]")


def _percentages(text: str) -> list[tuple[str, float, str]]:
    """(sign as written: '+', '-' or '', the number, the percentage as written)."""
    return [("-" if m.group(1) in ("-", "−") else m.group(1), float(m.group(2)), m.group(0)) for m in PERCENT.finditer(text)]


def percent_problems(paragraph: str, sheet: str) -> list[str]:
    """Percentages in the paragraph that the sheet does not state, or whose written sign differs from the sheet's.
    A sheet number without a sign (a share such as 44.5%) counts as positive."""
    known: dict[float, set[str]] = {}
    for sign, number, _ in _percentages(sheet):
        known.setdefault(number, set()).add(sign or "+")
    problems = []
    for sign, number, written in _percentages(paragraph):
        if number not in known or (sign and sign not in known[number]):
            problems.append(written.strip())
    return problems


def level_words(level: str) -> list[str]:
    """A verdict level's fixed words in every language the pages offer."""
    return [TABLES[language][f"verdict.level.{level}"] for language in LANGUAGES]


def verdict_problems(paragraph: str, sheet: str) -> list[str]:
    """Fixed verdict words in the paragraph for a level the sheet does not give (the sheet is English)."""
    given = {level for level in LEVELS if TABLES["en"][f"verdict.level.{level}"] in sheet}
    lowered = paragraph.lower()
    return [word for level in LEVELS if level not in given for word in level_words(level) if word.lower() in lowered]


# ---------------------------------------------------------------- 55B S-2: whole numbers and comparison words

# A number as written: 844, 1,314 (a thousands comma), 23.3.
NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
COMPARISON_ZH = ("更好", "更差", "较好", "较差", "不如", "好于", "差于", "优于", "劣于", "高于", "低于", "强于", "弱于", "胜过", "跑赢", "跑输")
COMPARISON_EN = re.compile(
    r"\b(better|worse|higher|lower|outperform|outperformed|outperforms|underperform|underperformed|underperforms|beat|beats)\b", re.IGNORECASE
)


def _without_fixed_words(paragraph: str) -> str:
    """The paragraph with its percentages and every verdict's fixed words, in every language, taken out."""
    rest = PERCENT.sub(" ", paragraph)
    for level in LEVELS:
        for word in level_words(level):
            rest = re.sub(re.escape(word), " ", rest, flags=re.IGNORECASE)
    return rest


def _numbers(text: str) -> list[str]:
    return [number.replace(",", "") for number in NUMBER.findall(text)]


def integer_problems(paragraph: str, sheet: str) -> list[str]:
    """Whole numbers in the paragraph (its percentages and the verdicts' fixed words taken out first) that the
    sheet does not state outside its percentages. "7 days", "30 days" pass: the sheet states its horizon.
    A number with a decimal point and no percent sign must be one of the sheet's numbers."""
    whole = {int(number) for number in _numbers(PERCENT.sub(" ", sheet)) if "." not in number}
    every = {float(number) for number in _numbers(sheet)}
    problems = []
    for number in _numbers(_without_fixed_words(paragraph)):
        if ("." in number and float(number) not in every) or ("." not in number and int(number) not in whole):
            problems.append(number)
    return problems


def comparison_problems(paragraph: str) -> list[str]:
    """Comparison words outside the verdicts' fixed words: a comparison the sheet does not make, in words of the model's own."""
    rest = _without_fixed_words(paragraph)
    return [word for word in COMPARISON_ZH if word in rest] + sorted({m.group(0).lower() for m in COMPARISON_EN.finditer(rest)})


# ---------------------------------------------------------------- 55B 第五节 S-9: no number, three sentences at most

DIGITS = re.compile(r"[0-9０-９]+(?:[.,．][0-9０-９]+)*|[%％]")  # a number, half- or full-width, or a percent sign
SENTENCE_END = re.compile(r"[。！？.!?]+")
MAX_SENTENCES = 3


def digit_problems(paragraph: str) -> list[str]:
    """Every number and percent sign in the paragraph: the model may write none (a number in words is not read here)."""
    return DIGITS.findall(paragraph)


def sentence_count(paragraph: str) -> int:
    """Sentences, counted at 。！？.!? — the sheet has no number, so no decimal point splits one."""
    return sum(1 for part in SENTENCE_END.split(paragraph) if part.strip())


def sentence_problems(paragraph: str) -> list[str]:
    count = sentence_count(paragraph)
    return [str(count)] if count > MAX_SENTENCES else []


# ---------------------------------------------------------------- 55B S-14: how far ahead, in no words at all

HORIZON_ZH = re.compile(r"第二天|次日|[0-9０-９一二三四五六七八九十百两几数半]+\s*个?\s*(?:天|日|周|星期|礼拜|月|年)\s*[之以]?后")
HORIZON_EN = re.compile(
    r"\b(?:the next day|the following day|(?:(?:an?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|a few|few|several|some|\d+)\s+)?"
    r"(?:days?|weeks?|months?|years?)\s+later)\b",
    re.IGNORECASE,
)


def horizon_problems(paragraph: str) -> list[str]:
    """Every way of saying how far ahead: the light's card states it, the sheet does not, and the model copied
    "a month later" from its own instructions for a light that looked three months on (55C 十一)."""
    return [m.group(0) for m in HORIZON_ZH.finditer(paragraph)] + [m.group(0) for m in HORIZON_EN.finditer(paragraph)]


def problems_message(paragraph: str, sheet: str) -> str:
    """What the rewrite request names; empty when the paragraph passes all eight guards.
    With advice words alone it is the sentence the summarizer always sent."""
    parts = []
    if violates(paragraph):
        parts.append("Your previous draft contained advice words (" + ", ".join(violates(paragraph)) + "). Rewrite it with facts only.")
    if percent_problems(paragraph, sheet):
        parts.append("Your previous draft gave percentages that are not in the fact sheet or carry the wrong sign ("
                     + ", ".join(percent_problems(paragraph, sheet)) + "). Copy every percentage from the fact sheet exactly, sign included.")
    if verdict_problems(paragraph, sheet):
        parts.append("Your previous draft stated a verdict the fact sheet does not give (" + ", ".join(verdict_problems(paragraph, sheet))
                     + "). Say the fact sheet's verdict in its exact words, or leave it out.")
    if integer_problems(paragraph, sheet):
        parts.append("Your previous draft gave numbers that are not in the fact sheet (" + ", ".join(integer_problems(paragraph, sheet))
                     + "). Use only the numbers the fact sheet states, for what it states them.")
    if comparison_problems(paragraph):
        parts.append("Your previous draft compared in words of its own (" + ", ".join(comparison_problems(paragraph))
                     + "). Compare only in the fact sheet's verdict words, or leave the comparison out.")
    if digit_problems(paragraph):
        parts.append("Your previous draft wrote numbers (" + ", ".join(digit_problems(paragraph))
                     + "). Write no number at all, no percentage.")
    if sentence_problems(paragraph):
        parts.append("Your previous draft had " + sentence_problems(paragraph)[0] + " sentences. Write two sentences, three at most.")
    if horizon_problems(paragraph):
        parts.append("Your previous draft said how far ahead (" + ", ".join(horizon_problems(paragraph))
                     + "). Leave out how far ahead, in any words: the page shows it next to the light.")
    return " ".join(parts)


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
        problems = problems_message(draft, fact_sheet)
        if problems:
            retry = user + "\n\n" + problems
            draft = self.model.chat_text(self.name, SYSTEM, retry, 0.0).strip()
        closing = disclaimer(language)
        if problems_message(draft, fact_sheet) or not draft:
            return f"{fallback}\n\n{closing}", "template"
        return f"{draft}\n\n{closing}", "model"
