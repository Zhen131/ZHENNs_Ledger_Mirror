"""The fields a note is broken into (v2: eight fields, six read by the model).

A note is whatever the trader typed at order time, in any language. Six
fields are filled by the extractor from the note alone; every one has an
``unstated`` value, and if the note does not say it, the field stays
unstated. Nothing is inferred from the market or from other trades — that
is the job of the arithmetic, not the language model.

Two more fields, ``certainty`` and ``self_control``, are filled by keyword
lists in ``keywords.py`` after the model has finished. They never enter the
model's schema, the checker or the multi-agent-vs-baseline comparison.

| field | values | who fills it | reference |
| --- | --- | --- | --- |
| valence | negative / neutral / positive / unstated | model | Russell 1980; Seo & Barrett 2007 |
| arousal | calm / activated / unstated | model | Russell 1980; Lo, Repin & Steenbarger 2005 |
| expectation | up / down / unsure / unstated | model | Hoffmann, Post & Pennings 2013 |
| intent | buy / add / sell / reduce / hold / wait / unstated | model | what was said vs what was done |
| reason | plan / news / technical / social / gut / cash_need / unstated | model | Barber & Odean 2008 (attention) |
| horizon | intraday / days / weeks / months / years / unstated | model | Hoffmann et al. 2013 |
| certainty | strong / weak / unstated | keywords | Loughran & McDonald 2011 |
| self_control | restrained / gave_in / unstated | keywords | Seo & Barrett 2007 |
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator


class Valence(str, Enum):
    negative = "negative"
    neutral = "neutral"
    positive = "positive"
    unstated = "unstated"


class Arousal(str, Enum):
    calm = "calm"
    activated = "activated"
    unstated = "unstated"


class Expectation(str, Enum):
    up = "up"
    down = "down"
    unsure = "unsure"
    unstated = "unstated"


class Intent(str, Enum):
    buy = "buy"
    add = "add"
    sell = "sell"
    reduce = "reduce"
    hold = "hold"
    wait = "wait"
    unstated = "unstated"


class Reason(str, Enum):
    plan = "plan"  # following a rule or schedule (e.g. regular buying)
    news = "news"  # news, fundamentals, adoption, on-chain data, "the story"
    technical = "technical"  # price levels, breakouts, charts
    social = "social"  # other people, groups, social media
    gut = "gut"  # a feeling, impulse, boredom
    cash_need = "cash_need"  # needs the money for something outside the market
    unstated = "unstated"


class Horizon(str, Enum):
    intraday = "intraday"
    days = "days"
    weeks = "weeks"
    months = "months"
    years = "years"
    unstated = "unstated"


class Certainty(str, Enum):
    strong = "strong"
    weak = "weak"
    unstated = "unstated"


class SelfControl(str, Enum):
    restrained = "restrained"  # wanted to do more and held back
    gave_in = "gave_in"  # knew better and did it anyway
    unstated = "unstated"


# Fields the model fills and the checker audits, in display order.
STATED_FIELDS = ("valence", "arousal", "expectation", "intent", "reason", "horizon")
# Fields filled by keyword lists after the model; never checked, never compared.
KEYWORD_FIELDS = ("certainty", "self_control")
ALL_FIELDS = STATED_FIELDS + KEYWORD_FIELDS


class EvidenceField(str, Enum):
    """The fields the model may quote evidence for."""

    valence = "valence"
    arousal = "arousal"
    expectation = "expectation"
    intent = "intent"
    reason = "reason"
    horizon = "horizon"


class ModelEvidence(BaseModel):
    field: EvidenceField
    quote: str = Field(description="the exact words from the note, copied character for character")


class ModelOutput(BaseModel):
    """What the extractor returns: the six model fields plus helpers. This is the model's JSON schema."""

    valence: Valence = Valence.unstated
    arousal: Arousal = Arousal.unstated
    expectation: Expectation = Expectation.unstated
    intent: Intent = Intent.unstated
    reason: Reason = Reason.unstated
    horizon: Horizon = Horizon.unstated
    assets_mentioned: list[str] = Field(default_factory=list)
    summary_en: str = Field(default="", description="one short English sentence restating the note; no interpretation")
    evidence: list[ModelEvidence] = Field(
        default_factory=list,
        description="one entry per field that is not unstated: the exact words from the note that justify the value",
    )


class Evidence(BaseModel):
    field: str
    quote: str

    @field_validator("field")
    @classmethod
    def _known(cls, value: str) -> str:
        if value not in ALL_FIELDS:
            raise ValueError(f"unknown evidence field {value!r}")
        return value


class NoteFields(BaseModel):
    """One note, broken into all eight fields. ``evidence`` quotes the note verbatim
    (for the keyword fields, the matched keyword)."""

    valence: Valence = Valence.unstated
    arousal: Arousal = Arousal.unstated
    expectation: Expectation = Expectation.unstated
    intent: Intent = Intent.unstated
    reason: Reason = Reason.unstated
    horizon: Horizon = Horizon.unstated
    certainty: Certainty = Certainty.unstated
    self_control: SelfControl = SelfControl.unstated
    assets_mentioned: list[str] = Field(default_factory=list)
    summary_en: str = ""
    evidence: list[Evidence] = Field(default_factory=list)

    @classmethod
    def from_model(cls, output: ModelOutput) -> "NoteFields":
        return cls.model_validate(output.model_dump())

    def stated_fields(self) -> list[str]:
        """Model fields that are not unstated (the keyword fields are never listed here)."""
        return [name for name in STATED_FIELDS if getattr(self, name).value != "unstated"]

    def value_of(self, name: str) -> str:
        return getattr(self, name).value

    def evidence_for(self, name: str) -> str | None:
        for item in self.evidence:
            if item.field == name:
                return item.quote
        return None

    def with_field_unstated(self, name: str) -> "NoteFields":
        data = self.model_dump()
        data[name] = "unstated"
        data["evidence"] = [e for e in data["evidence"] if e["field"] != name]
        return NoteFields.model_validate(data)

    def with_evidence(self, name: str, quote: str) -> "NoteFields":
        data = self.model_dump()
        data["evidence"] = [e for e in data["evidence"] if e["field"] != name] + [{"field": name, "quote": quote}]
        return NoteFields.model_validate(data)

    def with_value(self, name: str, value: str, quote: str | None) -> "NoteFields":
        data = self.model_dump()
        data[name] = value
        data["evidence"] = [e for e in data["evidence"] if e["field"] != name]
        if quote and value != "unstated":
            data["evidence"].append({"field": name, "quote": quote})
        return NoteFields.model_validate(data)


FIELD_ORDER = ALL_FIELDS + ("assets_mentioned", "summary_en", "evidence")


DEFINITIONS: dict[str, dict[str, str]] = {
    "valence": {
        "positive": "the note sounds good about it: likes it, is optimistic about it, is fine with it (喜欢, 看好, 还好, 不错, 舒服, 高兴)",
        "negative": "the note sounds bad about it: fear, panic, cannot take it, distrust, regret, anger (慌, 受不了, 不信, 后悔, 烦, 怕)",
        "neutral": "the note names a feeling that is neither good nor bad, or says it is calm about it (平静, 无所谓, 随便)",
        "unstated": "the note only states facts or actions and carries no attitude at all",
    },
    "arousal": {
        "calm": "composed, unhurried, deliberate (平静, 按部就班, 慢慢, 不急)",
        "activated": "worked up: excited, panicking, cannot resist, chasing, rushing (上头, 忍不住, 慌了, 冲, 追, 疯了, 受不了)",
        "unstated": "the note gives no sign of how worked up the trader is",
    },
    "expectation": {
        "up": "the trader says the price will go up (会涨, 看涨, 反弹, 见底, bullish)",
        "down": "the trader says the price will go down (会跌, 看跌, 还要跌, bearish)",
        "unsure": "the trader says they do not know where the price will go (看不懂, 不知道会怎样)",
        "unstated": "the note says nothing about where the price will go",
    },
    "intent": {
        "buy": "buying; 定投 (buying on a fixed schedule) counts as buying",
        "add": "buying more of something already held (加仓, 补一点, 补仓, 再买)",
        "sell": "selling all of a holding (清, 全卖, 跑)",
        "reduce": "selling part of a holding (减仓, 卖一部分, 止盈一半)",
        "hold": "keeping the holding, not trading (拿着, 不动)",
        "wait": "not trading yet, waiting for something (等, 先看看)",
        "unstated": "the note does not say what the trader is doing or plans to do",
    },
    "reason": {
        "plan": "following a rule, schedule or target set in advance (定投, 按计划, 止盈目标, 纪律)",
        "news": "news, fundamentals, adoption, on-chain data, ETFs, the asset's story (消息, 基本面, 链上数据, ETF)",
        "technical": "price levels, breakouts, chart patterns, support and resistance (突破, 回踩, 支撑, 均线)",
        "social": "other people, a group chat, social media, someone said (群里, 推特, 朋友说, 大家都)",
        "gut": "a feeling or impulse: boredom, fear of missing out, cannot resist, revenge (无聊, 怕错过, 忍不住, 拿回来)",
        "cash_need": "money is needed for something outside the market (房租, 学费, 要用钱)",
        "unstated": "the note gives no reason",
    },
    "horizon": {
        "intraday": "within the day (日内, 今天就)",
        "days": "a few days (几天)",
        "weeks": "a few weeks (几周)",
        "months": "a few months, medium term (几个月, 中期)",
        "years": "a year or more; 长期 / long-term counts as years (拿三年)",
        "unstated": "the note does not say how long the trader means to hold",
    },
    "certainty": {
        "strong": "the note uses words of certainty (一定, 肯定, 必须, 绝对, definitely, must)",
        "weak": "the note uses words of doubt or trial (可能, 也许, 试试, 不知道, maybe, probably)",
    },
    "self_control": {
        "restrained": "the trader wanted to do more and held back (忍住了, held back)",
        "gave_in": "the trader acted on an urge they say they could not resist, or against their own rule (忍不住, 没忍住, 还是买了)",
    },
}


GLOSSARY = """Trader shorthand that appears in notes:
- 定投 = buying a fixed amount on a schedule (intent buy, reason plan)
- 加仓 / 补一点 / 补仓 / 建仓 = buying more or building a position (intent add)
- 减仓 / 卖一部分 / 止盈一半 = selling part (intent reduce); 清 / 清了 / 全卖 = selling all (intent sell)
- 追 / 追了 / 怕错过 / 怕踏空 = chasing a move for fear of missing out (valence positive about the coin, arousal activated, reason gut)
- 跑 / 先跑 / 先出 = getting out (intent sell or reduce)
- 反弹 / 见底 = the trader expects a rise (expectation up); 还会跌 / 还要跌 = expects a fall (expectation down); 看不懂 = unsure
- 基本面 / 消息 / 链上数据 / ETF = news; 群里 / 推特 / 朋友说 = social; 突破 / 回踩 / 支撑 = technical
- 长期 / long-term / 拿三年 = years
- 要交房租 / 交学费 / 需要现金 = money needed outside the market (reason cash_need)
- 慌 / 受不了 / 不信 / 后悔 / 卖飞 = negative; 看好 / 喜欢 / 还好 / 还能涨 = positive; 无聊 / 随便 / 随手 = neutral
- 忍不住 / 没忍住 / 上头 / 疯了 = activated; 按纪律 / 不看价格 / 慢慢 = calm"""


def definition(field_name: str, value: object) -> str:
    return DEFINITIONS.get(field_name, {}).get(str(value), "")


def vocabulary() -> dict[str, list[str]]:
    """Allowed values of the six model fields."""
    return {
        "valence": [e.value for e in Valence],
        "arousal": [e.value for e in Arousal],
        "expectation": [e.value for e in Expectation],
        "intent": [e.value for e in Intent],
        "reason": [e.value for e in Reason],
        "horizon": [e.value for e in Horizon],
    }


def keyword_vocabulary() -> dict[str, list[str]]:
    return {
        "certainty": [e.value for e in Certainty],
        "self_control": [e.value for e in SelfControl],
    }
