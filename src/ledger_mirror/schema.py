"""The fields a note is broken into.

A note is whatever the trader typed at order time, in any language. The
extractor fills these fields from the note alone. Every field has an
``unstated`` value: if the note does not say it, the field stays unstated.
Nothing is inferred from the market or from other trades — that is the job of
the arithmetic, not the language model.

The vocabulary is a first draft assembled from trading-journal software
(emotion tags such as FOMO, revenge, calm), the trading-psychology literature
(fear, greed, hope, overconfidence), financial sentiment datasets
(bullish / bearish / neutral) and decision-journal templates (confidence,
horizon, expected outcome). It is meant to be trimmed, not extended.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Emotion(str, Enum):
    calm = "calm"
    confident = "confident"
    anxious = "anxious"
    fearful = "fearful"
    greedy = "greedy"
    fomo = "fomo"
    regret = "regret"
    revenge = "revenge"
    frustrated = "frustrated"
    hopeful = "hopeful"
    confused = "confused"
    bored = "bored"
    excited = "excited"
    unstated = "unstated"


class Intensity(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"
    unstated = "unstated"


class MarketView(str, Enum):
    """What the note says the price has been doing."""

    surging = "surging"
    rising = "rising"
    flat = "flat"
    falling = "falling"
    crashing = "crashing"
    volatile = "volatile"
    unstated = "unstated"


class Expectation(str, Enum):
    """What the note says will happen next."""

    bullish = "bullish"
    bearish = "bearish"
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
    fundamentals = "fundamentals"  # news, adoption, on-chain data, "the story"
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


class SelfControl(str, Enum):
    restrained = "restrained"  # wanted to do more and held back
    gave_in = "gave_in"  # knew better and did it anyway
    unstated = "unstated"


STATED_FIELDS = ("emotion", "intensity", "market_view", "expectation", "intent", "reason", "horizon", "forced", "self_control")


class EvidenceField(str, Enum):
    emotion = "emotion"
    intensity = "intensity"
    market_view = "market_view"
    expectation = "expectation"
    intent = "intent"
    reason = "reason"
    horizon = "horizon"
    forced = "forced"
    self_control = "self_control"


class Evidence(BaseModel):
    field: EvidenceField
    quote: str = Field(description="the exact words from the note, copied character for character")


class NoteFields(BaseModel):
    """One note, broken into fields. ``evidence`` quotes the note verbatim."""

    emotion: Emotion = Emotion.unstated
    intensity: Intensity = Intensity.unstated
    market_view: MarketView = MarketView.unstated
    expectation: Expectation = Expectation.unstated
    intent: Intent = Intent.unstated
    reason: Reason = Reason.unstated
    horizon: Horizon = Horizon.unstated
    forced: bool = False
    self_control: SelfControl = SelfControl.unstated
    assets_mentioned: list[str] = Field(default_factory=list)
    summary_en: str = Field(default="", description="one short English sentence restating the note; no interpretation")
    evidence: list[Evidence] = Field(
        default_factory=list,
        description="one entry per field that is not unstated: the exact words from the note that justify the value",
    )

    def stated_fields(self) -> list[str]:
        names = []
        for name in STATED_FIELDS:
            if name == "forced":
                if self.forced:
                    names.append(name)
            elif getattr(self, name).value != "unstated":
                names.append(name)
        return names

    def evidence_for(self, name: str) -> str | None:
        for item in self.evidence:
            if item.field.value == name:
                return item.quote
        return None

    def with_field_unstated(self, name: str) -> "NoteFields":
        data = self.model_dump()
        data[name] = False if name == "forced" else "unstated"
        data["evidence"] = [e for e in data["evidence"] if e["field"] != name]
        return NoteFields.model_validate(data)

    def with_evidence(self, name: str, quote: str) -> "NoteFields":
        data = self.model_dump()
        data["evidence"] = [e for e in data["evidence"] if e["field"] != name] + [{"field": name, "quote": quote}]
        return NoteFields.model_validate(data)


FIELD_ORDER = (
    "emotion",
    "intensity",
    "market_view",
    "expectation",
    "intent",
    "reason",
    "horizon",
    "forced",
    "self_control",
    "assets_mentioned",
    "summary_en",
    "evidence",
)


DEFINITIONS: dict[str, dict[str, str]] = {
    "emotion": {
        "calm": "composed, unhurried, following a routine",
        "confident": "sure of the decision",
        "anxious": "uneasy, nervous, worried",
        "fearful": "afraid of losing, panicking, cannot take it",
        "greedy": "wants more gain, thinks it can go higher",
        "fomo": "afraid of missing out on a move, chasing it",
        "regret": "wishes a past action had been different",
        "revenge": "trying to win back a loss or a missed move",
        "frustrated": "annoyed, fed up",
        "hopeful": "expects things to turn around without giving a reason",
        "confused": "does not understand what is happening",
        "bored": "acting for lack of anything better to do",
        "excited": "thrilled, eager",
    },
    "intensity": {
        "low": "a mild feeling",
        "medium": "a clear feeling",
        "high": "a strong feeling: cannot resist, cannot take it, panicking",
    },
    "market_view": {
        "surging": "the price rose a lot or very fast",
        "rising": "the price has been going up (涨, 反弹, 拉)",
        "flat": "the price has been going sideways",
        "falling": "the price has been going down",
        "crashing": "the price fell a lot or very fast",
        "volatile": "the price swings both ways",
    },
    "expectation": {
        "bullish": "the trader says the price will go up",
        "bearish": "the trader says the price will go down",
        "unsure": "the trader says they do not know where the price will go",
    },
    "intent": {
        "buy": "buying; 定投 (buying on a fixed schedule) counts as buying",
        "add": "buying more of something already held (加仓, 补一点, 补仓)",
        "sell": "selling all of a holding",
        "reduce": "selling part of a holding",
        "hold": "keeping the holding, not trading",
        "wait": "not trading yet, waiting for something",
    },
    "reason": {
        "plan": "following a rule, schedule or target set in advance (定投, 按计划, 止盈目标)",
        "fundamentals": "the asset's story: news (消息), fundamentals (基本面), adoption, on-chain data (链上数据), ETFs",
        "technical": "price levels, breakouts, chart patterns",
        "social": "other people, a group chat, social media",
        "gut": "a feeling or impulse: boredom, fear of missing out, cannot resist",
        "cash_need": "money is needed for something outside the market",
    },
    "horizon": {
        "intraday": "within the day",
        "days": "a few days",
        "weeks": "a few weeks",
        "months": "a few months, medium term",
        "years": "a year or more; 长期 / long-term counts as years",
    },
    "forced": {
        "True": "the trade was made because money was needed for something outside the market",
    },
    "self_control": {
        "restrained": "the trader wanted to do more and held back",
        "gave_in": "the trader acted on an urge they say they could not resist, or against their own rule",
    },
}


GLOSSARY = """Trader shorthand that appears in notes:
- 定投 = buying a fixed amount on a schedule (intent buy, reason plan)
- 加仓 / 补一点 / 补仓 / 建仓 = buying more or building a position (intent add)
- 减仓 / 卖一部分 / 止盈一半 = selling part (intent reduce); 清 / 清了 / 全卖 = selling all (intent sell)
- 追 / 追了 = chasing a rising price (usually fomo); 怕错过 / 怕踏空 = fear of missing out (emotion fomo)
- 跑 / 先跑 / 先出 = getting out (intent sell or reduce)
- 反弹 = the price bounced up (market_view rising); 拉 / 涨疯了 = surging; 跌穿 / 跌成这样 = falling or crashing
- 基本面 / 消息 / 链上数据 / ETF = fundamentals; 群里 / 推特 = social
- 长期 / long-term = years; 拿三年 = years
- 要交房租 / 交学费 / 需要现金 = money needed outside the market (forced true, reason cash_need)
- 忍住了 = restrained; 忍不住 / 没忍住 = gave_in"""


def definition(field_name: str, value: object) -> str:
    return DEFINITIONS.get(field_name, {}).get(str(value), "")


def vocabulary() -> dict[str, list[str]]:
    return {
        "emotion": [e.value for e in Emotion],
        "intensity": [e.value for e in Intensity],
        "market_view": [e.value for e in MarketView],
        "expectation": [e.value for e in Expectation],
        "intent": [e.value for e in Intent],
        "reason": [e.value for e in Reason],
        "horizon": [e.value for e in Horizon],
        "self_control": [e.value for e in SelfControl],
    }
