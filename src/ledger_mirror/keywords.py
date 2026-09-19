"""Two fields read by keyword lists, not by the model: ``certainty`` and
``self_control``. They are filled after the extractor / checker loop, and the
matched keyword is written as evidence.

Rules: negations and longer phrases are matched before shorter ones; English
words match whole words only, case-insensitively (``must`` never matches
``mustard``). 不一定 / 不肯定 / 不确定 / 不太肯定 / not necessarily / not sure
are doubt, not certainty, although they contain a certainty word. 没忍住 and
忍不住 are giving in although they contain 忍住. 还是买了 preceded by 想了想 /
看了看 / 算了 is a considered decision, not giving in.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .schema import NoteFields

CERTAINTY_NEGATIONS = ("不一定", "不肯定", "不确定", "不太肯定", "not necessarily", "not sure")
CERTAINTY_STRONG = (
    "一定", "肯定", "必须", "绝对", "确定", "确信", "肯定会", "一定会", "稳了", "百分百",
    "definitely", "certainly", "must", "sure", "for sure", "no doubt", "obviously",
)
CERTAINTY_WEAK = (
    "可能", "也许", "大概", "不知道", "试试", "试一试", "试一下", "好像", "不确定", "说不定", "或许", "估计", "应该会",
    "看看", "赌一把", "不好说", "拿不准",
    "maybe", "perhaps", "probably", "not sure", "might", "could", "I think", "seems", "possibly",
)
GAVE_IN = (
    "忍不住", "没忍住", "还是买了", "还是卖了", "又追了", "没管住", "管不住手", "破戒", "手痒",
    "couldn't resist", "gave in", "caved", "couldn't help",
)
RESTRAINED = ("忍住", "忍住了", "忍住没买", "忍住不", "held back", "held off", "resisted", "stayed put")
CONSIDERED = ("想了想", "看了看", "算了")
CONSIDERED_WINDOW = 8  # characters before 还是买了 / 还是卖了 that may hold a considered phrase


@dataclass(frozen=True)
class Match:
    keyword: str
    start: int
    end: int


def _pattern(keyword: str) -> re.Pattern[str]:
    if re.search(r"[A-Za-z]", keyword):
        return re.compile(r"(?<![A-Za-z])" + re.escape(keyword).replace(r"\'", "'") + r"(?![A-Za-z])", re.IGNORECASE)
    return re.compile(re.escape(keyword))


def find_all(text: str, keywords: tuple[str, ...], masked: list[tuple[int, int]] | None = None) -> list[Match]:
    """Every occurrence of every keyword, longest keywords first, skipping masked spans."""
    masked = masked or []
    matches: list[Match] = []
    for keyword in sorted(keywords, key=len, reverse=True):
        for hit in _pattern(keyword).finditer(text):
            if any(hit.start() < m_end and hit.end() > m_start for m_start, m_end in masked):
                continue
            if any(hit.start() < m.end and hit.end() > m.start for m in matches):
                continue  # already covered by a longer keyword
            matches.append(Match(keyword=hit.group(0), start=hit.start(), end=hit.end()))
    return sorted(matches, key=lambda m: m.start)


def certainty(text: str) -> tuple[str, str | None]:
    """('strong' | 'weak' | 'unstated', matched keyword)."""
    negations = find_all(text, CERTAINTY_NEGATIONS)
    masked = [(m.start, m.end) for m in negations]
    strong = find_all(text, CERTAINTY_STRONG, masked)
    if strong:
        return "strong", strong[0].keyword
    weak = find_all(text, CERTAINTY_WEAK, masked)
    if negations or weak:
        first = sorted(negations + weak, key=lambda m: m.start)[0]
        return "weak", first.keyword
    return "unstated", None


def self_control(text: str) -> tuple[str, str | None]:
    """('restrained' | 'gave_in' | 'unstated', matched keyword)."""
    gave = []
    for match in find_all(text, GAVE_IN):
        if match.keyword in ("还是买了", "还是卖了"):
            before = text[max(0, match.start - CONSIDERED_WINDOW) : match.start]
            if any(phrase in before for phrase in CONSIDERED):
                continue
        gave.append(match)
    masked = [(m.start, m.end) for m in find_all(text, GAVE_IN)]
    restrained = find_all(text, RESTRAINED, masked)
    if gave:
        return "gave_in", gave[0].keyword
    if restrained:
        return "restrained", restrained[0].keyword
    return "unstated", None


def apply_keywords(fields: NoteFields, note: str) -> NoteFields:
    """Fill certainty and self_control from the note; evidence = the matched keyword."""
    value, keyword = certainty(note)
    fields = fields.with_value("certainty", value, keyword)
    value, keyword = self_control(note)
    return fields.with_value("self_control", value, keyword)
