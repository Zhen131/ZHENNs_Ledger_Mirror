"""Every sentence the demo pages show, in every language the pages offer.

One table per language, the same keys in each; ``text(language, key)`` reads
one entry. The English table holds the sentences byte for byte as the pages
rendered them before this module existed (``tests/golden/`` proves it), so
English never changes when a language is added. Adding a language is one
more table plus one entry in ``LANGUAGES``; the guards in
``tests/test_i18n.py`` list what is still missing.

Keys are named by area and element (``sidebar.title``,
``indicator.A3.subline``, ``value.valence.positive``), never by file.
Placeholders are ``{name}`` and must be the same in every language.

Not in here, on purpose: the trader's own words, asset symbols, numbers,
dates, references (``Odean 1998``), the command line's output, the prompts
the agents read, and the machine values of the fields (``positive``,
``cash_need``) — the table only decides how a machine value is displayed.

No Streamlit here: the tables are plain data and the tests read them offline.
"""

from __future__ import annotations

from collections.abc import Callable

DEFAULT_LANGUAGE = "en"

# Registered languages have a table; listed languages are the ones the switch
# offers and the guards require to be complete. A half-translated language
# may be registered without being listed.
LANGUAGES: tuple[str, ...] = ("en", "zh-CN")

# What the switch shows for each language: each name in its own language, never translated.
NATIVE_NAMES: dict[str, str] = {"en": "English", "zh-CN": "中文"}

# Keys whose value is deliberately the same in every language, with the reason. Kept short on purpose.
SAME_IN_EVERY_LANGUAGE: dict[str, str] = {
    "sidebar.title": "the product's name",
    "app.title": "the product's name again, as the browser tab shows it (a plain apostrophe, no HTML entity)",
    "chart.quadrants.count": "the statistician's n = 3 reads the same in every language (05A D-6)",
}

# (language, key) pairs that fell back to English at runtime. A test asserts it stays empty.
MISSING: set[tuple[str, str]] = set()


EN: dict[str, str] = {
    # ---- sidebar
    "sidebar.eyebrow": "Local-only mirror",
    "sidebar.title": "Zhenn&#8217;s Ledger Mirror",
    "sidebar.foot.reads": "Reads one exported backup on this machine and writes nothing.",
    "sidebar.foot.counts": "{decision_trades} decision trades · {with_words} with your own words.",
    "sidebar.language": "Language",
    # ---- navigation (also the page titles)
    "nav.checkup": "Check-up",
    "nav.mirror": "Mirror",
    "nav.look": "Look before you leap",
    # ---- the banner on every page when the ledger is simulated (53B S-6)
    "banner.simulated": "Simulated ledger: the trades and notes are simulated and belong to no real account.",
    # ---- page head
    "page.eyebrow": "Encrypted ledger, mirrored locally",
    "page.status": "Nothing leaves this machine",
    # ---- app
    "app.title": "Zhenn's Ledger Mirror",
    "app.loading": "Reading the ledger…",
    # ---- page 1: check-up
    "checkup.headline.decision_trades.label": "Decision trades",
    "checkup.headline.decision_trades.sub": "trades that were your own decisions",
    "checkup.headline.with_words.label": "Trades with words",
    "checkup.headline.with_words.sub": "carry a sentence you wrote",
    "checkup.headline.months.label": "Months covered",
    "checkup.headline.months.sub": "first trade to the latest one",
    "checkup.details.title": "Details",
    "checkup.details.sub": "Monthly turnover month by month (Barber & Odean definition, the orange line), A6 in the liquidation definition, and the four counts behind A1.",
    # ---- the six indicator cards
    "indicator.A1.name": "disposition effect",
    "indicator.A1.subline": "PGR − PLR · PGR {pgr}, PLR {plr}",
    "indicator.A1.n_label": "sale days",
    "indicator.A2.name": "monthly turnover",
    "indicator.A2.subline": "Barber & Odean 2000 definition · month-end definition {month_end}",
    "indicator.A2.n_label": "months",
    "indicator.A3.name": "chasing",
    "indicator.A3.subline": "baseline {baseline} · 30-day mean of those {top} vs the rest {rest}",
    "indicator.A3.subline_none": "share of buys in the asset's top 10% of 24-hour moves",
    "indicator.A3.n_label": "buys",
    "indicator.A4.name": "adding after a loss",
    "indicator.A4.subline": "next buy as a share of holdings · after a loss · after a gain",
    "indicator.A4.n_label": "sells followed by a buy",
    "indicator.A5.name": "rank effect",
    "indicator.A5.subline": "baseline {baseline} · sold the best or worst position",
    "indicator.A5.n_label": "sells",
    "indicator.A6.name": "repurchase after a sale",
    "indicator.A6.subline": "bought back within 90 days, any sale · after a gain · after a loss",
    "indicator.A6.n_label": "sells",
    "indicator.not_enough": "not enough",
    # ---- the status word under each card
    "status.ok": "enough trades",
    "status.small": "small sample",
    "status.none": "not computable",
    # ---- the Details card, right-hand table
    "details.a6.title": "A6 · repurchase after a liquidation",
    "details.after_gain": "after a gain",
    "details.after_loss": "after a loss",
    "details.a1.title": "A1 · the four counts behind PGR and PLR",
    "details.realised_gains": "realised gains",
    "details.paper_gains": "paper gains",
    "details.realised_losses": "realised losses",
    "details.paper_losses": "paper losses",
    # ---- page 2: mirror
    "mirror.headline.with_words.label": "With words",
    "mirror.headline.with_words.sub": "decision trades with a sentence of yours",
    "mirror.headline.silent.label": "Silent",
    "mirror.headline.silent.sub": "decision trades without one",
    "mirror.headline.mean.label": "Mean 30-day score, with words vs silent",
    "mirror.headline.mean.sub": "over {due_with_words} and {due_silent} trades whose 30 days have passed",
    "mirror.table.title": "What you said, what you did, what happened next",
    "mirror.table.sub": "Every decision trade that carries your own words, oldest first. A score is the price move 7, 30 and 90 days later, positive when the decision turned out right.",
    "mirror.toggle": "Show all eight fields",
    "mirror.quadrants.title": "How you felt vs what happened",
    "mirror.quadrants.sub": "Mean 30-day score by how you felt when you wrote; hollow = fewer than 3 trades. Not shown: {excluded} trades with words whose feeling was neutral or unstated.",
    # ---- the mirror table
    "table.date": "Date",
    "table.asset": "Asset",
    "table.side": "Side",
    "table.source": "Source",
    "table.what_you_wrote": "What you wrote",
    "table.score_days": "{n} d",
    "table.empty": "No trade carries your own words yet.",
    "side.buy": "Buy",
    "side.sell": "Sell",
    "source.at_the_time": "at the time",
    "source.recalled": "recalled",
    "source.journal": "journal",
    "score.not_yet": "not yet",
    # ---- the eight fields and every value they can take (display only; the data keeps the machine value)
    "field.valence": "valence",
    "field.arousal": "arousal",
    "field.expectation": "expectation",
    "field.intent": "intent",
    "field.reason": "reason",
    "field.horizon": "horizon",
    "field.certainty": "certainty",
    "field.self_control": "self-control",
    "value.valence.negative": "negative",
    "value.valence.neutral": "neutral",
    "value.valence.positive": "positive",
    "value.valence.unstated": "unstated",
    "value.arousal.calm": "calm",
    "value.arousal.activated": "activated",
    "value.arousal.unstated": "unstated",
    "value.expectation.up": "up",
    "value.expectation.down": "down",
    "value.expectation.unsure": "unsure",
    "value.expectation.unstated": "unstated",
    "value.intent.buy": "buy",
    "value.intent.add": "add",
    "value.intent.sell": "sell",
    "value.intent.reduce": "reduce",
    "value.intent.hold": "hold",
    "value.intent.wait": "wait",
    "value.intent.unstated": "unstated",
    "value.reason.plan": "plan",
    "value.reason.news": "news",
    "value.reason.technical": "technical",
    "value.reason.social": "social",
    "value.reason.gut": "gut",
    "value.reason.cash_need": "cash_need",
    "value.reason.unstated": "unstated",
    "value.horizon.intraday": "intraday",
    "value.horizon.days": "days",
    "value.horizon.weeks": "weeks",
    "value.horizon.months": "months",
    "value.horizon.years": "years",
    "value.horizon.unstated": "unstated",
    "value.certainty.strong": "strong",
    "value.certainty.weak": "weak",
    "value.certainty.unstated": "unstated",
    "value.self_control.restrained": "restrained",
    "value.self_control.gave_in": "gave_in",
    "value.self_control.unstated": "unstated",
    # ---- the two charts
    "chart.turnover.axis": "turnover per month",
    "chart.turnover.month": "month",
    "chart.turnover.barber_odean": "Barber & Odean",
    "chart.turnover.month_end": "month-end",
    "chart.quadrants.axis": "mean 30-day score (%)",
    "chart.quadrants.quadrant": "quadrant",
    "chart.quadrants.trades": "trades",
    "chart.quadrants.count": "n = {n}",
    # ---- page 3: look before you leap
    "look.input.title": "What are you thinking right now?",
    "look.input.sub": "Write it the way you would write it in the ledger. Nothing you type is saved.",
    "look.button": "Look",
    "look.hint": "about 30–60 seconds on this machine",
    "look.spinner": "Reading your words, then your records…",
    "look.fields.title": "In fields",
    "look.fields.sub": "What your sentence states, field by field; a field the sentence does not state stays unstated.",
    "look.fields.field": "Field",
    "look.fields.value": "Value",
    "look.fields.evidence": "Evidence, word for word",
    "look.facts.title": "Facts from your records",
    "look.facts.sub": "Counted from the trades that match the stated fields. Fewer than three matches give dates only.",
    "look.byline": "Written by {source} · {seconds} s",
    "look.source.model": "model",
    "look.source.template": "template",
    "look.disclaimer": "This is a summary of your own past records, not investment advice.",
    "look.error.empty": "Write down what you are thinking first; the box is empty.",
    "look.error.ollama_down": "Ollama is not running on this machine. Start it with ollama serve and try again.",
    "look.light.meta": "against all your {kind} · {days}-day score",
    "journal.title": "Only written, never ordered",
    "journal.sub": "Diary entries that read like this one, scored as if you had acted on them; counted apart from your trades.",
    "journal.light.meta": "against all your {kind} · {days}-day score",
    # ---- page 3: the K-line chart (53B)
    "kline.title": "Similar moments on the K-line",
    "kline.sub": "One asset at a time. ▲ a buy, ▼ a sell, ● a diary entry; green turned out right, red wrong, grey not due yet or without a direction — at the light's horizon.",
    "kline.caption": "This is your past, not the future chart.",
    "kline.capped": "{total} in all; only the newest {shown} are marked.",
    "kline.none": "No similar moment was found, so there is no chart.",
    "kline.no_candles": "No cached candles for {asset}, so there is no chart for it.",
    "kline.assets": "Asset",
    "kline.mode": "View",
    "kline.mode.overview": "Overview",
    "kline.mode.around": "Around that moment",
    "kline.back": "Back to overview",
    "kline.mark.buy": "Buy · {price}",
    "kline.mark.sell": "Sell · {price}",
    "kline.mark.journal_buy": "Diary · leaning buy",
    "kline.mark.journal_sell": "Diary · leaning sell",
    "kline.mark.journal_none": "Diary · no lean",
    "kline.mark.day": "+{days} d",
    # ---- the crowd's mood: alternative.me's Crypto Fear & Greed Index (54B); the five levels are the provider's own names
    "crowd.level.extreme_fear": "Extreme Fear",
    "crowd.level.fear": "Fear",
    "crowd.level.neutral": "Neutral",
    "crowd.level.greed": "Greed",
    "crowd.level.extreme_greed": "Extreme Greed",
    "crowd.none": "no index that day",
    "crowd.today": "Crowd today: {mood}",
    "crowd.on_day": "Crowd on {day}: {mood}",
    "crowd.that_day": "Crowd that day: {mood}",
    "crowd.source": "alternative.me's Crypto Fear & Greed Index, by UTC date; shown next to your records, never used to judge them",
    "moments.col.crowd": "Crowd that day",
    "crowd.buy.title": "Crowd mood × your buys",
    "crowd.buy.sub": "Each of your buys under the crowd's mood of its day (UTC), from alternative.me's Crypto Fear & Greed Index, cached up to {last}. {days}-day scores; right means above zero. Counts only: no verdict, no light.",
    "crowd.sell.title": "Crowd mood × your sells",
    "crowd.sell.sub": "Each of your sells under the crowd's mood of its day (UTC), from alternative.me's Crypto Fear & Greed Index, cached up to {last}. {days}-day scores; right means above zero. Counts only: no verdict, no light.",
    "crowd.col.level": "Crowd that day",
    "crowd.col.n": "Trades",
    "crowd.col.due": "Due at {days} days",
    "crowd.col.share": "Right",
    "crowd.col.mean": "Mean score",
    "crowd.row.usual": "Your usual (all of them)",
    "crowd.row.missing": "No index that day",
    # ---- page 3: the similar moments' list (53B)
    "moments.title": "Similar moments",
    "moments.sub": "Newest first. Pick a row and the chart above jumps to it: 30 days before, 30 days after.",
    "moments.tab.trades": "Trades {n}",
    "moments.tab.journal": "Diary {n}",
    "moments.empty": "None.",
    "moments.col.date": "Date (UTC)",
    "moments.col.asset": "Asset",
    "moments.col.kind": "Kind",
    "moments.col.price": "Price",
    "moments.col.score": "{days} days later",
    "moments.col.outcome": "Right or wrong",
    "moments.col.words": "What you wrote",
    "moment.kind.buy": "Buy",
    "moment.kind.sell": "Sell",
    "moment.kind.journal_buy": "Diary, leaning buy",
    "moment.kind.journal_sell": "Diary, leaning sell",
    "moment.kind.journal_none": "Diary, no lean",
    "moment.outcome.right": "right",
    "moment.outcome.wrong": "wrong",
    "moment.outcome.not_due": "not due yet",
    "moment.outcome.no_direction": "no direction",
    # ---- the fact sheet (the English one is also what the model reads)
    "facts.now": "What you wrote just now, in fields: {fields}",
    "facts.now_nothing": "nothing the fields can hold",
    "facts.none": "Similar past moments: none found in your records.",
    "facts.few": "Similar past moments: {n} (matched on {fields}), on {dates}. Fewer than {min_group}: too few to average, so no scores are given.",
    "facts.many": "Similar past moments: {n}, matched on {fields}.",
    "facts.of_those.buy": "Of those, {n} were buys.",
    "facts.of_those.sell": "Of those, {n} were sells.",
    "facts.too_recent": "  {n} of them are too recent to score at any horizon yet.",
    "facts.horizon": "  {days} days later: {due} due, {right} turned out right, mean score {mean}, worst {worst}, best {best}.",
    "facts.silent": "For comparison, {n} of your trades carry no words at all.",
    # ---- the model-free paragraph
    "template.none": "There is no earlier moment in your records that reads like this one, so there is nothing to compare it with yet.",
    "template.few": "You have been here {times} before, judging by what you wrote: on {dates}. That is too few moments to average, so no score is given.",
    "template.once": "once",
    "template.times": "{n} times",
    "template.many": "You have been here {n} times before, judging by what you wrote.",
    "template.horizon": "{days} days later: {due} due, {right} turned out right, mean score {mean}, worst {worst}, best {best}",
    # ---- the light (52B): how far ahead it looks, added after the fact sheet's own lines
    "verdict.days.said": "The horizon you gave is {horizon}, so the light reads the {days}-day scores.",
    "verdict.days.unsaid": "You did not say how long, so the light reads the {days}-day scores.",
    "verdict.kind.buy": "buys",
    "verdict.kind.sell": "sells",
    "verdict.extra": "{days}-day scores of the {kind}: {due} due, {right} turned out right, mean score {mean}, worst {worst}, best {best}.",
    "verdict.usual": "Your usual {kind}: {due} with a {days}-day score, {right} turned out right ({share}), mean score {mean}.",
    "verdict.usual_none": "Your usual {kind}: none has a {days}-day score yet.",
    "verdict.line": "Verdict for {kind}: {level}.",
    # the four levels in fixed words: the page, the fact sheet, the template and the summarizer's guard all use these
    "verdict.level.worse": "worse than your usual",
    "verdict.level.better": "better than your usual",
    "verdict.level.no_difference": "no clear difference from your usual",
    "verdict.level.too_few": "too few to judge",
    "verdict.sentence": "Compared by the {days}-day score with all your {kind}: {level}.",
    # ---- the sheet the model reads (55B S-1): only the light's horizon, no worst or best
    "sheet.horizon": "  {days}-day scores: {due} due, {right} turned out right ({share}), mean score {mean}.",
    "sheet.horizon_none": "  {days}-day scores: none is due yet.",
    "sheet.journal_horizon": "  Had you acted on them, the {days}-day scores: {due} due, {right} turned out right ({share}), mean score {mean}.",
    "sheet.journal_horizon_none": "  Had you acted on them, the {days}-day scores: none is due yet.",
    # ---- page 3 said plainly (55B S-3 to S-6): what the sentence was read as, the sentence under the light, the small tables
    "plain.read.title": "The mirror read your sentence as",
    "plain.read.sep": ": ",
    "plain.read.relaxed": "left out to find enough similar moments",
    "plain.read.unmatched": "nothing in your records matches these",
    "plain.read.horizon": "only decides how far ahead the light looks",
    "plain.how.label": "How the light is judged",
    "plain.how.text": "How it is judged: from all your usual {kind}, as many are drawn at random as there are like this one, {draws} times. Only when fewer than {tail} of the draws come out this bad (or this good) does the light come on. This is a permutation test, a kind of Monte Carlo sampling; the random seed is fixed, so the same sentence always gets the same verdict.",
    "plain.conclusion.buy": "Buys like this one: of {due} with a {days}-day score, {right} turned out right ({share}). All your buys: of {usual_due} with a {days}-day score, {usual_right} turned out right ({usual_share}).",
    "plain.conclusion.sell": "Sells like this one: of {due} with a {days}-day score, {right} turned out right ({share}). All your sells: of {usual_due} with a {days}-day score, {usual_right} turned out right ({usual_share}).",
    "plain.conclusion.journal_buy": "Diary entries like this one, leaning to buying: of {due} with a {days}-day score, {right} would have turned out right ({share}). All your diary entries leaning to buying: of {usual_due} with a {days}-day score, {usual_right} would have turned out right ({usual_share}).",
    "plain.conclusion.journal_sell": "Diary entries like this one, leaning to selling: of {due} with a {days}-day score, {right} would have turned out right ({share}). All your diary entries leaning to selling: of {usual_due} with a {days}-day score, {usual_right} would have turned out right ({usual_share}).",
    "plain.too_few.buy": "Buys like this one: only {due} with a {days}-day score, too few to judge.",
    "plain.too_few.sell": "Sells like this one: only {due} with a {days}-day score, too few to judge.",
    "plain.too_few.journal_buy": "Diary entries like this one, leaning to buying: only {due} with a {days}-day score, too few to judge.",
    "plain.too_few.journal_sell": "Diary entries like this one, leaning to selling: only {due} with a {days}-day score, too few to judge.",
    # ---- the diary (52B S-4): entries written without an order, their own block after the light
    "journal.none": "Diary entries written without an order that read like this: none.",
    "journal.few": "Diary entries written without an order that read like this: {n} (matched on {fields}), on {dates}. Fewer than {min_group}: too few to average, so no scores are given.",
    "journal.many": "Diary entries written without an order that read like this: {n}, matched on {fields}.",
    "journal.of_those.buy": "Of those, {n} lean to buying.",
    "journal.of_those.sell": "Of those, {n} lean to selling.",
    "journal.too_recent": "  {n} of them are too recent to score at any horizon yet.",
    "journal.horizon": "  Had you acted on them, {days} days later: {due} due, {right} turned out right, mean score {mean}, worst {worst}, best {best}.",
    "journal.neither": "{n} of them lean neither way: {days} days later the price had moved {mean} on average ({due} due).",
    "journal.neither_not_yet": "{n} of them lean neither way; none is {days} days old yet.",
    "journal.kind.buy": "diary entries leaning to buying",
    "journal.kind.sell": "diary entries leaning to selling",
    "journal.usual": "Your usual {kind}: {due} with a {days}-day score, {right} turned out right ({share}), mean score {mean}.",
    "journal.usual_none": "Your usual {kind}: none has a {days}-day score yet.",
    "journal.line": "Verdict for {kind}: {level}.",
    # ---- punctuation that differs between languages (no word in it, so the Chinese guard does not ask for a Chinese character)
    "punct.list": ", ",  # between the items of a list: field=value pairs, dates
    "punct.clause": " ",  # between the clauses of the template paragraph
    "punct.end": ".",  # the template paragraph's full stop
    "punct.sentence": " ",  # between two sentences: the template paragraph and the light's sentence after it
    "punct.open_quote": "“",  # around your own words under the K-line chart
    "punct.close_quote": "”",
}

# Simplified Chinese. Terms follow the batch documents (02A, 04A, 05A) and README.zh.md:
# one concept, one word. Numbers, signs, dates and the separator · are exactly the English ones.
ZH: dict[str, str] = {
    # ---- sidebar
    "sidebar.eyebrow": "只在本机的镜子",
    "sidebar.title": "Zhenn&#8217;s Ledger Mirror",
    "sidebar.foot.reads": "只读这台电脑上的一份导出备份，不写任何文件。",
    "sidebar.foot.counts": "{decision_trades} 笔决策交易 · {with_words} 笔有你自己写的话。",
    "sidebar.language": "语言",
    # ---- navigation (also the page titles)
    "nav.checkup": "体检",
    "nav.mirror": "镜子",
    "nav.look": "下单前照一下",
    # ---- 模拟账本时每页顶上的横幅（53B S-6）
    "banner.simulated": "模拟账本：交易和话都是模拟的，不代表任何真实账户。",
    # ---- page head
    "page.eyebrow": "加密账本，在本机照镜子",
    "page.status": "什么都不会离开这台电脑",
    # ---- app
    "app.title": "Zhenn's Ledger Mirror",
    "app.loading": "正在读账本…",
    # ---- page 1: check-up
    "checkup.headline.decision_trades.label": "决策交易",
    "checkup.headline.decision_trades.sub": "你自己拿主意的交易",
    "checkup.headline.with_words.label": "有话的交易",
    "checkup.headline.with_words.sub": "带着你写的一句话",
    "checkup.headline.months.label": "覆盖月数",
    "checkup.headline.months.sub": "从第一笔到最近一笔",
    "checkup.details.title": "细节",
    "checkup.details.sub": "逐月换手率（Barber & Odean 口径，橙色线）、清仓口径下的 A6、A1 背后的四个计数。",
    # ---- the six indicator cards
    "indicator.A1.name": "处置效应",
    "indicator.A1.subline": "PGR 减 PLR · PGR {pgr}，PLR {plr}",
    "indicator.A1.n_label": "个卖出日",
    "indicator.A2.name": "月换手率",
    "indicator.A2.subline": "Barber & Odean 2000 口径 · 月末口径 {month_end}",
    "indicator.A2.n_label": "个月",
    "indicator.A3.name": "追高",
    "indicator.A3.subline": "基准 {baseline} · 这些买入的 30 天平均成绩 {top}，其余买入 {rest}",
    "indicator.A3.subline_none": "买入落在该币 24 小时涨幅前 10% 的占比",
    "indicator.A3.n_label": "笔买入",
    "indicator.A4.name": "亏了之后加码",
    "indicator.A4.subline": "下一笔买入占持仓的比例 · 亏了之后 · 赚了之后",
    "indicator.A4.n_label": "笔卖出后又买入",
    "indicator.A5.name": "排名效应",
    "indicator.A5.subline": "基准 {baseline} · 卖掉的是收益最高或最低的持仓",
    "indicator.A5.n_label": "笔卖出",
    "indicator.A6.name": "回购效应",
    "indicator.A6.subline": "90 天内买回，任意卖出 · 赚了之后 · 亏了之后",
    "indicator.A6.n_label": "笔卖出",
    "indicator.not_enough": "样本不够",
    # ---- the status word under each card
    "status.ok": "样本够",
    "status.small": "样本小",
    "status.none": "算不出",
    # ---- the Details card, right-hand table
    "details.a6.title": "A6 · 清仓后回购",
    "details.after_gain": "赚了之后",
    "details.after_loss": "亏了之后",
    "details.a1.title": "A1 · PGR 与 PLR 背后的四个计数",
    "details.realised_gains": "已实现盈利",
    "details.paper_gains": "浮盈",
    "details.realised_losses": "已实现亏损",
    "details.paper_losses": "浮亏",
    # ---- page 2: mirror
    "mirror.headline.with_words.label": "有话",
    "mirror.headline.with_words.sub": "带着你一句话的决策交易",
    "mirror.headline.silent.label": "沉默",
    "mirror.headline.silent.sub": "没有话的决策交易",
    "mirror.headline.mean.label": "30 天平均成绩：有话 · 沉默",
    "mirror.headline.mean.sub": "分别按 {due_with_words} 笔和 {due_silent} 笔已满 30 天的交易算",
    "mirror.table.title": "你说的、你做的、后来的",
    "mirror.table.sub": "每一笔带着你自己的话的决策交易，最早的在前。成绩是 7、30、90 天后的价格变动，决定对了为正。",
    "mirror.toggle": "显示全部八个格子",
    "mirror.quadrants.title": "当时的情绪与后来的结果",
    "mirror.quadrants.sub": "按你写话时的情绪分组的 30 天平均成绩；空心 = 不足 3 笔。未画出：{excluded} 笔有话但情绪为中性或未说的交易。",
    # ---- the mirror table
    "table.date": "日期",
    "table.asset": "币",
    "table.side": "买卖",
    "table.source": "来源",
    "table.what_you_wrote": "你写的话",
    "table.score_days": "{n} 天",
    "table.empty": "还没有一笔交易带着你自己写的话。",
    "side.buy": "买入",
    "side.sell": "卖出",
    "source.at_the_time": "当时写的",
    "source.recalled": "回忆补写",
    "source.journal": "笔记里的",
    "score.not_yet": "未到期",
    # ---- the eight fields and every value they can take (display only; the data keeps the machine value)
    "field.valence": "情绪好坏",
    "field.arousal": "情绪强弱",
    "field.expectation": "预期",
    "field.intent": "打算",
    "field.reason": "理由",
    "field.horizon": "期限",
    "field.certainty": "确定性",
    "field.self_control": "自控",
    "value.valence.negative": "负面",
    "value.valence.neutral": "中性",
    "value.valence.positive": "正面",
    "value.valence.unstated": "未说",
    "value.arousal.calm": "平静",
    "value.arousal.activated": "激动",
    "value.arousal.unstated": "未说",
    "value.expectation.up": "看涨",
    "value.expectation.down": "看跌",
    "value.expectation.unsure": "不确定",
    "value.expectation.unstated": "未说",
    "value.intent.buy": "买入",
    "value.intent.add": "加仓",
    "value.intent.sell": "卖出",
    "value.intent.reduce": "减仓",
    "value.intent.hold": "持有",
    "value.intent.wait": "观望",
    "value.intent.unstated": "未说",
    "value.reason.plan": "按计划",
    "value.reason.news": "消息",
    "value.reason.technical": "技术面",
    "value.reason.social": "别人说的",
    "value.reason.gut": "直觉",
    "value.reason.cash_need": "要用钱",
    "value.reason.unstated": "未说",
    "value.horizon.intraday": "日内",
    "value.horizon.days": "几天",
    "value.horizon.weeks": "几周",
    "value.horizon.months": "几个月",
    "value.horizon.years": "几年",
    "value.horizon.unstated": "未说",
    "value.certainty.strong": "肯定",
    "value.certainty.weak": "犹豫",
    "value.certainty.unstated": "未说",
    "value.self_control.restrained": "忍住了",
    "value.self_control.gave_in": "没忍住",
    "value.self_control.unstated": "未说",
    # ---- the two charts
    "chart.turnover.axis": "每月换手率",
    "chart.turnover.month": "月份",
    "chart.turnover.barber_odean": "Barber & Odean 口径",
    "chart.turnover.month_end": "月末口径",
    "chart.quadrants.axis": "30 天平均成绩（%）",
    "chart.quadrants.quadrant": "情绪格",
    "chart.quadrants.trades": "笔数",
    "chart.quadrants.count": "n = {n}",
    # ---- page 3: look before you leap
    "look.input.title": "你现在在想什么？",
    "look.input.sub": "像在账本里那样写。你打的字不会被保存。",
    "look.button": "照一下",
    "look.hint": "在这台电脑上大约要 30–60 秒",
    "look.spinner": "先读你的话，再读你的记录…",
    "look.fields.title": "拆成格子",
    "look.fields.sub": "你这句话说了什么，一格一格列出；没说到的格子就是未说。",
    "look.fields.field": "格子",
    "look.fields.value": "值",
    "look.fields.evidence": "原话依据，一字不改",
    "look.facts.title": "你记录里的事实",
    "look.facts.sub": "从格子相符的交易里数出来的。相符不足三笔时只给日期。",
    "look.byline": "由{source}写成 · {seconds} 秒",
    "look.source.model": "模型",
    "look.source.template": "兜底模板",
    "look.disclaimer": "这只是你自己过去记录的汇总，不是投资建议。",
    "look.error.empty": "先把你在想的写下来；框里是空的。",
    "look.error.ollama_down": "这台电脑上的 Ollama 没有在运行。用 ollama serve 启动它，再试一次。",
    "look.light.meta": "和你平时所有的{kind}比 · 看 {days} 天",
    "journal.title": "只写没下单的日记",
    "journal.sub": "读起来像这句话的日记，按「如果照着做了」打分；和交易分开算。",
    "journal.light.meta": "和你平时所有{kind}比 · 看 {days} 天",
    # ---- 页 3：K 线图（53B）
    "kline.title": "相似时刻在 K 线上",
    "kline.sub": "一次看一个币。▲ 买入，▼ 卖出，● 日记；绿的是后来对了，红的是错了，灰的是还没到期或没有方向——都按灯看的那个期限算。",
    "kline.caption": "这是过去的你，不是未来的 K 线。",
    "kline.capped": "共 {total} 个，只标了最近 {shown} 个。",
    "kline.none": "没有找到相似时刻，所以不画图。",
    "kline.no_candles": "{asset} 没有缓存的 K 线，所以画不出它的图。",
    "kline.assets": "币",
    "kline.mode": "看法",
    "kline.mode.overview": "总览",
    "kline.mode.around": "那一笔前后",
    "kline.back": "回到总览",
    "kline.mark.buy": "买入 · {price}",
    "kline.mark.sell": "卖出 · {price}",
    "kline.mark.journal_buy": "日记 · 偏买",
    "kline.mark.journal_sell": "日记 · 偏卖",
    "kline.mark.journal_none": "日记 · 没方向",
    "kline.mark.day": "+{days} 天",
    # ---- 人群情绪：alternative.me 的加密货币恐惧贪婪指数（54B）；五档用它自己的名字
    "crowd.level.extreme_fear": "极度恐惧",
    "crowd.level.fear": "恐惧",
    "crowd.level.neutral": "中性",
    "crowd.level.greed": "贪婪",
    "crowd.level.extreme_greed": "极度贪婪",
    "crowd.none": "那天没有指数",
    "crowd.today": "今天人群：{mood}",
    "crowd.on_day": "{day} 人群：{mood}",
    "crowd.that_day": "那天人群：{mood}",
    "crowd.source": "alternative.me 的加密货币恐惧贪婪指数，按 UTC 日期；只摆在你的记录旁边，从不用来判你的对错",
    "moments.col.crowd": "那天人群",
    "crowd.buy.title": "人群情绪 × 你的买入",
    "crowd.buy.sub": "你的每一笔买入，按那天（UTC）的人群情绪分档；指数来自 alternative.me 的加密货币恐惧贪婪指数，缓存到 {last}。看 {days} 天成绩，对 = 大于零。只报数，不下结论、不亮灯。",
    "crowd.sell.title": "人群情绪 × 你的卖出",
    "crowd.sell.sub": "你的每一笔卖出，按那天（UTC）的人群情绪分档；指数来自 alternative.me 的加密货币恐惧贪婪指数，缓存到 {last}。看 {days} 天成绩，对 = 大于零。只报数，不下结论、不亮灯。",
    "crowd.col.level": "那天人群",
    "crowd.col.n": "笔数",
    "crowd.col.due": "{days} 天到期",
    "crowd.col.share": "对的比例",
    "crowd.col.mean": "平均成绩",
    "crowd.row.usual": "你平时（全部）",
    "crowd.row.missing": "缺指数",
    # ---- 页 3：相似时刻列表（53B）
    "moments.title": "相似时刻",
    "moments.sub": "新的在上。点一行，上面的图就跳过去：前 30 天、后 30 天。",
    "moments.tab.trades": "交易 {n}",
    "moments.tab.journal": "日记 {n}",
    "moments.empty": "没有。",
    "moments.col.date": "日期（UTC）",
    "moments.col.asset": "币",
    "moments.col.kind": "类型",
    "moments.col.price": "价格",
    "moments.col.score": "{days} 天后",
    "moments.col.outcome": "对错",
    "moments.col.words": "原话",
    "moment.kind.buy": "买入",
    "moment.kind.sell": "卖出",
    "moment.kind.journal_buy": "日记偏买",
    "moment.kind.journal_sell": "日记偏卖",
    "moment.kind.journal_none": "日记没方向",
    "moment.outcome.right": "对",
    "moment.outcome.wrong": "错",
    "moment.outcome.not_due": "没到期",
    "moment.outcome.no_direction": "没方向",
    # ---- the fact sheet (shown only; the model always reads the English one)
    "facts.now": "你刚写的话，拆成格子：{fields}",
    "facts.now_nothing": "没有一格能装下",
    "facts.none": "过去的相似时刻：你的记录里没有找到。",
    "facts.few": "过去的相似时刻：{n} 笔（按 {fields} 匹配），日期 {dates}。不足 {min_group} 笔：太少，不算平均，所以不给成绩。",
    "facts.many": "过去的相似时刻：{n} 笔，按 {fields} 匹配。",
    "facts.of_those.buy": "其中 {n} 笔是买入。",
    "facts.of_those.sell": "其中 {n} 笔是卖出。",
    "facts.too_recent": "  其中 {n} 笔太近，任何期限都还算不出成绩。",
    "facts.horizon": "  {days} 天后：{due} 笔到期，{right} 笔对了，平均成绩 {mean}，最低 {worst}，最高 {best}。",
    "facts.silent": "作为对照，你有 {n} 笔交易完全没有话。",
    # ---- the model-free paragraph
    "template.none": "你的记录里还没有读起来像这一刻的时刻，所以暂时没有可以比较的。",
    "template.few": "照你写的话看，你以前来过这里：{times}，日期 {dates}。时刻太少，不算平均，所以不给成绩。",
    "template.once": "一次",
    "template.times": "{n} 次",
    "template.many": "照你写的话看，你以前来过这里 {n} 次",
    "template.horizon": "{days} 天后：{due} 笔到期，{right} 笔对了，平均成绩 {mean}，最低 {worst}，最高 {best}",
    # ---- the light (52B)
    "verdict.days.said": "你说的期限是{horizon}，所以灯看 {days} 天。",
    "verdict.days.unsaid": "没说期限，灯看 {days} 天。",
    "verdict.kind.buy": "买入",
    "verdict.kind.sell": "卖出",
    "verdict.extra": "{kind}的 {days} 天成绩：{due} 笔到期，{right} 笔对了，平均成绩 {mean}，最低 {worst}，最高 {best}。",
    "verdict.usual": "你平时的{kind}：{days} 天到期 {due} 笔，对 {right} 笔（{share}），平均成绩 {mean}。",
    "verdict.usual_none": "你平时的{kind}：还没有一笔到了 {days} 天。",
    "verdict.line": "{kind}的结论：{level}。",
    "verdict.level.worse": "比平时差",
    "verdict.level.better": "比平时好",
    "verdict.level.no_difference": "看不出差别",
    "verdict.level.too_few": "次数太少，不下结论",
    "verdict.sentence": "按 {days} 天成绩，和你所有的{kind}比：{level}。",
    # ---- the sheet the model reads (55B S-1)
    "sheet.horizon": "  {days} 天后：{due} 笔到期，{right} 笔对了（{share}），平均成绩 {mean}。",
    "sheet.horizon_none": "  {days} 天后：还没有一笔到期。",
    "sheet.journal_horizon": "  如果照着做了，{days} 天后：{due} 条到期，{right} 条对了（{share}），平均成绩 {mean}。",
    "sheet.journal_horizon_none": "  如果照着做了，{days} 天后：还没有一条到期。",
    # ---- page 3 said plainly (55B S-3 to S-6)
    "plain.read.title": "镜子把你这句话读成了",
    "plain.read.sep": "：",
    "plain.read.relaxed": "为了凑够次数，这几格没用上",
    "plain.read.unmatched": "你的记录里没有一笔对得上这几格",
    "plain.read.horizon": "只决定灯看几天，不参与找相似",
    "plain.how.label": "怎么判的",
    "plain.how.text": "怎么判的：从你平时所有的{kind}里，随机抽同样多笔，抽 {draws} 次。抽出来这么差（或这么好）的不到 {tail}，才亮灯。这叫置换检验，是一种蒙特卡洛抽样；随机种子固定，同一句话永远同一个结论。",
    "plain.conclusion.buy": "像这样的买入，过去满 {days} 天的有 {due} 笔，对了 {right} 笔（{share}）；你平时的买入满 {days} 天的有 {usual_due} 笔，对了 {usual_right} 笔（{usual_share}）。",
    "plain.conclusion.sell": "像这样的卖出，过去满 {days} 天的有 {due} 笔，对了 {right} 笔（{share}）；你平时的卖出满 {days} 天的有 {usual_due} 笔，对了 {usual_right} 笔（{usual_share}）。",
    "plain.conclusion.journal_buy": "像这样的日记（偏买），过去满 {days} 天的有 {due} 条，照着做了对 {right} 条（{share}）；你平时偏买的日记满 {days} 天的有 {usual_due} 条，照着做了对 {usual_right} 条（{usual_share}）。",
    "plain.conclusion.journal_sell": "像这样的日记（偏卖），过去满 {days} 天的有 {due} 条，照着做了对 {right} 条（{share}）；你平时偏卖的日记满 {days} 天的有 {usual_due} 条，照着做了对 {usual_right} 条（{usual_share}）。",
    "plain.too_few.buy": "像这样的买入，满 {days} 天的只有 {due} 笔，太少，不下结论。",
    "plain.too_few.sell": "像这样的卖出，满 {days} 天的只有 {due} 笔，太少，不下结论。",
    "plain.too_few.journal_buy": "像这样的日记（偏买），满 {days} 天的只有 {due} 条，太少，不下结论。",
    "plain.too_few.journal_sell": "像这样的日记（偏卖），满 {days} 天的只有 {due} 条，太少，不下结论。",
    # ---- the diary (52B S-4)
    "journal.none": "只写没下单的日记里，像这样的：没有。",
    "journal.few": "只写没下单的日记里，像这样的有 {n} 条（按 {fields} 匹配），日期 {dates}。不足 {min_group} 条：太少，不算平均，所以不给成绩。",
    "journal.many": "只写没下单的日记里，像这样的有 {n} 条，按 {fields} 匹配。",
    "journal.of_those.buy": "其中 {n} 条偏买。",
    "journal.of_those.sell": "其中 {n} 条偏卖。",
    "journal.too_recent": "  其中 {n} 条太近，任何期限都还算不出成绩。",
    "journal.horizon": "  如果照着做了，{days} 天后：{due} 条到期，{right} 条对了，平均成绩 {mean}，最低 {worst}，最高 {best}。",
    "journal.neither": "其中 {n} 条不偏买也不偏卖：{days} 天后价格平均变动 {mean}（{due} 条到期）。",
    "journal.neither_not_yet": "其中 {n} 条不偏买也不偏卖；还没有一条到了 {days} 天。",
    "journal.kind.buy": "偏买的日记",
    "journal.kind.sell": "偏卖的日记",
    "journal.usual": "你平时{kind}：{days} 天到期 {due} 条，对 {right} 条（{share}），平均成绩 {mean}。",
    "journal.usual_none": "你平时{kind}：还没有一条到了 {days} 天。",
    "journal.line": "{kind}的结论：{level}。",
    # ---- punctuation
    "punct.list": "、",
    "punct.clause": "；",
    "punct.end": "。",
    "punct.sentence": "",
    "punct.open_quote": "「",
    "punct.close_quote": "」",
}

TABLES: dict[str, dict[str, str]] = {"en": EN, "zh-CN": ZH}


def is_language(code: object) -> bool:
    """True for a language the switch offers (listed, not merely registered)."""
    return isinstance(code, str) and code in LANGUAGES


def text(language: str, key: str, **values: object) -> str:
    """The sentence ``key`` in ``language``. A key the English table does not
    have is a programming error and raises; a key the language's table does
    not have falls back to English and is recorded in ``MISSING``."""
    if key not in EN:
        raise KeyError(f"no such interface text: {key!r}")
    table = TABLES.get(language, EN)
    sentence = table.get(key)
    if sentence is None:
        MISSING.add((language, key))
        sentence = EN[key]
    return sentence.format(**values) if values else sentence


def translator(language: str) -> Callable[..., str]:
    """``t = translator(lang); t(key, **values)``."""

    def t(key: str, **values: object) -> str:
        return text(language, key, **values)

    return t


def field_label(language: str, field: str) -> str:
    """How a field is named on screen (``self_control`` → ``self-control``)."""
    return text(language, f"field.{field}")


def value_label(language: str, field: str, value: object) -> str:
    """How a field's value is shown: a dash for none or silent, otherwise the
    table's word for the machine value; a value the table does not know is shown as it is."""
    if value is None or value == "silent" or (isinstance(value, float) and value != value):
        return "—"
    key = f"value.{field}.{value}"
    return text(language, key) if key in EN else str(value)


__all__ = [
    "DEFAULT_LANGUAGE", "EN", "LANGUAGES", "MISSING", "NATIVE_NAMES", "SAME_IN_EVERY_LANGUAGE", "TABLES", "ZH",
    "field_label", "is_language", "text", "translator", "value_label",
]
