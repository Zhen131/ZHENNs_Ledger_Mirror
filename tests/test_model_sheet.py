"""55B S-1, S-2: the model reads only the light's horizon, and two more guards hold its paragraph to that
sheet — every whole number is one the sheet states, and comparisons are made only in the verdict's fixed
words. A scripted model, no Ollama."""

from __future__ import annotations

import re
from datetime import timedelta

import pytest

from ledger_mirror import outcomes
from ledger_mirror.agents.client import LocalModel
from ledger_mirror.look import build_look, look_template, model_lines
from ledger_mirror.ui.data import LookResult, load_demo, run_look
from tests.conftest import SAMPLE, utc, write_cached_candles
from tests.test_journal import JOURNAL, JOURNAL_FIELDS
from tests.test_no_journal_golden import FIELDS, FIXED_NOW, NOTE
from tests.test_ui_data import write_fields
from tests.test_verdict import RIGHT, WRONG, _book, thought

DIGIT = re.compile(r"[0-9０-９%％]")
# 55B S-14: how far ahead, in the words the sheet said it in until then — none of them is on the sheet any more
WHEN = {1: "the next day", 7: "a week later", 30: "a month later", 90: "three months later", 120: "four months later"}
WHEN_ZH = {1: "第二天", 7: "一周后", 30: "一个月后", 90: "三个月后", 120: "四个月后"}
LEVEL_WORDS = ("worse than your usual", "better than your usual", "no clear difference from your usual", "too few to judge")


def says_no_number_nor_diary(sheet: str) -> None:
    """55B 第五节 S-8: not one digit or percent sign, one verdict in fixed words, nothing of the diary."""
    assert not DIGIT.search(sheet), DIGIT.findall(sheet)
    assert sum(sheet.count(words) for words in LEVEL_WORDS) == 1, sheet
    assert "diary" not in sheet.lower() and "journal" not in sheet.lower()


def says_no_horizon(sheet: str) -> None:
    """55B S-14: not how far ahead the light looks, in any of the words it was said in (the light's card states it)."""
    said = [words for words in (*WHEN.values(), *WHEN_ZH.values(), "days later", "天后") if words in sheet.lower()]
    assert not said, said


# ---------------------------------------------------------------- S-1, 第五节 S-8: what the sheet holds


def test_a_thought_that_says_seven_days_gets_no_horizon_on_the_sheet():
    """「七天内会赚」 is extracted as horizon = days: the light looks 7 days on, and the sheet says neither that nor any number (S-14)."""
    look = build_look(thought(valence="positive", intent="buy", expectation="up", horizon="days"), _book([WRONG] * 20, [RIGHT] * 60 + [WRONG] * 20))
    sheet = look.model_sheet()
    assert look.days == 7
    says_no_number_nor_diary(sheet)
    says_no_horizon(sheet)
    assert sheet.splitlines() == [
        "What you wrote just now, in fields: valence=positive, intent=buy, expectation=up",
        "The light compares buys like this one with all your buys.",
        "Verdict for buys: worse than your usual.",
    ]
    assert "30 days later" in look.sheet() and "90 days later" in look.sheet()  # the old sheet is untouched


@pytest.mark.parametrize("horizon, days", [("intraday", 1), ("days", 7), ("weeks", 30), ("months", 90), ("years", 120)])
def test_every_horizon_gets_the_same_second_line_and_the_sheet_holds_no_number_nor_horizon(horizon, days):
    look = build_look(thought(valence="positive", intent="buy", horizon=horizon), _book([WRONG] * 20, [RIGHT] * 60 + [WRONG] * 20, sells=(RIGHT, WRONG)))
    sheet = look.model_sheet()
    assert look.days == days
    says_no_number_nor_diary(sheet)
    says_no_horizon(sheet)
    says_no_horizon("\n".join(model_lines(look, "zh-CN")))
    assert sheet.splitlines()[1] == "The light compares buys like this one with all your buys." and "sells" not in sheet  # only the main light's type


def test_with_a_diary_and_both_types_the_sheet_holds_only_the_main_lights_verdict(tmp_path, sample_backup, fake_store):
    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    demo = load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=FIXED_NOW, journal=JOURNAL, journal_fields=JOURNAL_FIELDS)
    from ledger_mirror.schema import NoteFields

    look = build_look(NoteFields.model_validate({"valence": "positive"}), demo.table, demo.journal)
    assert look.journal is not None and look.journal.facts.matched is not None  # a diary was read, and is left out
    sheet = look.model_sheet()
    says_no_number_nor_diary(sheet)
    assert sheet == "\n".join(model_lines(look, "en")) and sheet.splitlines()[-1] == "Verdict for buys: too few to judge."
    from tests.test_i18n import _facts_table  # four buys and two sells among the similar ones: two lights, one main

    both = build_look(NoteFields.model_validate({"valence": "positive", "intent": "sell"}), _facts_table())
    assert set(both.facts.by_type) == {"buy", "sell"} and both.main == "sell"
    says_no_number_nor_diary(both.model_sheet())
    from ledger_mirror.i18n import text

    assert both.model_sheet().splitlines()[-1] == f"Verdict for sells: {text('en', f'verdict.level.{both.light.level}')}." and "buys" not in both.model_sheet()


def test_too_few_similar_ones_say_too_few_and_give_no_dates():
    look = build_look(thought(valence="positive", intent="buy"), _book([WRONG] * 2, [RIGHT] * 10))
    sheet = look.model_sheet()
    says_no_number_nor_diary(sheet)
    assert "Verdict for buys: too few to judge." in sheet and "2025-01-01" in look.sheet()  # the dates stay in the old sheet only


def test_the_chinese_wording_says_the_same_in_words():
    look = build_look(thought(valence="positive", intent="buy", horizon="years"), _book([RIGHT] * 20, [RIGHT] * 20 + [WRONG] * 60))
    lines = model_lines(look, "zh-CN")
    assert not DIGIT.search("".join(lines))
    says_no_horizon("".join(lines))
    assert lines == ["你刚写的话，拆成格子：情绪好坏=正面、打算=买入", "灯把像这样的买入和你平时所有的买入比。", "买入的结论：比平时好。"]


# ---------------------------------------------------------------- S-1: the page and the command line both hand the model this sheet


def recording_model(monkeypatch, answer: str = "You have been here before, judging by what you wrote.") -> list[str]:
    prompts: list[str] = []
    monkeypatch.setattr(LocalModel, "chat_json", lambda self, agent, system, user, schema, temperature, seed=7: FIELDS[agent])
    monkeypatch.setattr(LocalModel, "chat_text", lambda self, agent, system, user, temperature, seed=7: prompts.append(user) or answer)
    return prompts


def test_the_page_hands_the_model_the_model_sheet(tmp_path, sample_backup, fake_store, monkeypatch):
    write_fields(tmp_path / "notes_fields.jsonl", sample_backup)
    demo = load_demo(SAMPLE, tmp_path, fields=tmp_path / "notes_fields.jsonl", store=fake_store, now=FIXED_NOW, journal=JOURNAL, journal_fields=JOURNAL_FIELDS)
    prompts = recording_model(monkeypatch)
    result = run_look(NOTE, demo.table, language="zh-CN", journal=demo.journal)
    assert isinstance(result, LookResult) and result.source == "model" and len(prompts) == 1
    from ledger_mirror.schema import NoteFields

    look = build_look(NoteFields.model_validate(FIELDS["extractor"]), demo.table, demo.journal)
    assert prompts[0].startswith("Fact sheet:\n" + look.model_sheet() + "\n\nWrite the mirror.")
    says_no_number_nor_diary(prompts[0].split("\n\nWrite the mirror.")[0])


def test_the_command_line_hands_the_model_the_model_sheet_and_prints_the_old_one(tmp_path, sample_backup, monkeypatch, capsys):
    from ledger_mirror.cli import main

    fields = tmp_path / "notes_fields.jsonl"
    write_fields(fields, sample_backup)
    data_dir = tmp_path / "cli"
    write_cached_candles(data_dir, ("BTC", "SOL", "ETH", "DOGE"), utc(2024, 12, 1), FIXED_NOW)
    monkeypatch.setattr(outcomes, "coverage_window", lambda moments, days: (min(moments) - timedelta(days=1), FIXED_NOW))
    prompts = recording_model(monkeypatch)
    assert main(["--data-dir", str(data_dir), "--offline", "look", str(SAMPLE), NOTE, "--fields", str(fields)]) == 0
    out = capsys.readouterr().out
    sheet = prompts[0].split("Fact sheet:\n", 1)[1].split("\n\nWrite the mirror.")[0]
    says_no_number_nor_diary(sheet)
    says_no_horizon(sheet)
    assert "The light compares buys like this one with all your buys." in sheet
    assert "  7 days later: 3 due, 0 turned out right" in out and "worst -2426.1%" in out  # what `look` prints is the old sheet
    assert "Mirror (model):\nYou have been here before" in out


# ---------------------------------------------------------------- S-2: the two new guards, through the page (a scripted model)


def _table_51d():
    """51D's case in miniature: 119 similar buys, 40 right at 7 days but 27 at 30; 725 more buys, 349 of them right
    at every horizon — so the usual at 30 days is 844 due, 376 right (44.5%), and the light is worse."""
    import pandas as pd

    from ledger_mirror.mirror import mirror_table
    from ledger_mirror.schema import NoteFields
    from ledger_mirror.verdict import LOOK_HORIZONS

    def scores(right_at: dict[int, bool]) -> dict:
        return {f"score_{h}d": RIGHT if right_at[h] else WRONG for h in LOOK_HORIZONS}

    rows = []
    for i in range(119):
        right_at = {1: i < 50, 7: i < 40, 30: i < 27, 90: i < 50, 120: i < 50}
        rows.append((f"g{i}", "positive", scores(right_at)))
    for i in range(725):
        rows.append((f"o{i}", "negative", scores({h: i < 349 for h in LOOK_HORIZONS})))
    scored = pd.DataFrame([
        {"trade_id": i, "occurred_at": f"2025-01-{1 + n % 28:02d}", "asset_symbol": "BTC", "type": "buy", "has_words": True, "non_decision": False, **s}
        for n, (i, _, s) in enumerate(rows)
    ])
    fields = {i: NoteFields.model_validate({"valence": v, "intent": "buy"}) for i, v, _ in rows}
    return mirror_table(scored, fields, {}, horizons=LOOK_HORIZONS)


SENTENCE = "BTC又涨了，我有点慌，先买一点。"
READ_AS = {
    "extractor": {
        "valence": "positive", "arousal": "unstated", "expectation": "unstated", "intent": "buy", "reason": "unstated", "horizon": "unstated",
        "assets_mentioned": ["BTC"], "summary_en": "It rose again; buying a little.",
        "evidence": [{"field": "valence", "quote": "又涨了"}, {"field": "intent", "quote": "先买一点"}],
    },
    "checker": {"supported": True, "reason": "fine"},
}
# 55B 第五节 S-8: two sentences, no number — what the moment was read as, then the main light's verdict in its words;
# S-14: and no horizon ("Looking a month later," / "看一个月后，" taken out)
CLEAN_EN = "Your words read as a happy moment, ready to buy. Buys like this one came out worse than your usual."
CLEAN_ZH = "这句话被读成心情不错、想买入的时刻。像这样的买入比平时差。"


def look_51d(monkeypatch, drafts: list[str], language: str = "en"):
    prompts: list[str] = []

    def chat_text(self, agent, system, user, temperature, seed=7):
        prompts.append(user)
        return drafts.pop(0) if len(drafts) > 1 else drafts[0]

    monkeypatch.setattr(LocalModel, "chat_json", lambda self, agent, system, user, schema, temperature, seed=7: READ_AS[agent])
    monkeypatch.setattr(LocalModel, "chat_text", chat_text)
    return run_look(SENTENCE, _table_51d(), language=language), prompts


def test_the_sheet_behind_51ds_case_says_worse_and_holds_no_number_nor_horizon():
    from ledger_mirror.schema import NoteFields

    look = build_look(NoteFields.model_validate(READ_AS["extractor"]), _table_51d())
    sheet = look.model_sheet()
    assert look.light.level == "worse" and (look.light.group_due, look.light.group_right, look.light.usual.due, look.light.usual.right) == (119, 27, 844, 376)
    assert "all your buys." in sheet and "Verdict for buys: worse than your usual." in sheet and not DIGIT.search(sheet)
    says_no_horizon(sheet)
    assert "  7 days later: 119 due, 40 turned out right" in look.sheet()  # the 40 is a 7-day number: in the old sheet only


def test_51d_a_seven_day_count_said_of_the_similar_ones_is_stopped(monkeypatch):
    """51D I: "Of the 119 similar past moments, 40 turned out right" — 40 is not in the 30-day sheet."""
    said = "Of the 119 similar past moments, 40 turned out right. Verdict for buys: worse than your usual."
    result, prompts = look_51d(monkeypatch, [said])
    assert result.source == "template" and len(prompts) == 2
    assert "Your previous draft gave numbers that are not in the fact sheet (119, 40)." in prompts[1]  # the sheet states no number now
    assert result.paragraph.endswith("Compared by the 30-day score with all your buys: worse than your usual.")


def test_51d_a_comparison_in_words_of_its_own_is_stopped(monkeypatch):
    said = "Your usual buys have a worse 30-day score. Verdict for buys: worse than your usual."
    result, prompts = look_51d(monkeypatch, [said])
    assert result.source == "template" and len(prompts) == 2
    assert "Your previous draft compared in words of its own (worse)." in prompts[1]


def test_a_chinese_comparison_in_words_of_its_own_is_stopped(monkeypatch):
    result, prompts = look_51d(monkeypatch, ["你平时的买入表现更差。买入的结论：比平时差。"], "zh-CN")
    assert result.source == "template" and len(prompts) == 2 and "(更差)" in prompts[1]
    assert result.paragraph.endswith("按 30 天成绩，和你所有的买入比：比平时差。")


@pytest.mark.parametrize("language, clean", [("en", CLEAN_EN), ("zh-CN", CLEAN_ZH)])
def test_a_clean_paragraph_passes_in_either_language(monkeypatch, language, clean):
    result, prompts = look_51d(monkeypatch, [clean], language)
    assert result.source == "model" and result.paragraph == clean and len(prompts) == 1


def test_a_paragraph_fixed_on_the_rewrite_is_kept(monkeypatch):
    result, prompts = look_51d(monkeypatch, ["Of the 119 similar past moments, 40 turned out right.", CLEAN_EN])
    assert result.source == "model" and result.paragraph == CLEAN_EN and len(prompts) == 2


# ---------------------------------------------------------------- the two guards on their own


def test_integer_guard_reads_whole_numbers_outside_percentages():
    from ledger_mirror.agents.summarizer import integer_problems

    sheet = "Similar past moments: 119.\n  30-day scores: 116 due, 27 turned out right (23.3%), mean score -1.8%.\nYour usual buys: 1314 with a 30-day score. On 2025-01-20."
    assert integer_problems("116 due, 27 right, 23.3%, -1.8%, 30 days, 1,314 in all, on 2025-01-20", sheet) == []
    assert integer_problems("40 turned out right", sheet) == ["40"]
    assert integer_problems("23 of them", sheet) == ["23"]  # 23 is only inside a percentage of the sheet
    assert integer_problems("a mean of -1.8 and 2.5", sheet) == ["2.5"]  # a decimal without a percent sign must be one of the sheet's
    assert integer_problems("七天里有三笔", sheet) == []  # numbers in words are not read


def test_comparison_guard_leaves_the_fixed_words_alone():
    from ledger_mirror.agents.summarizer import comparison_problems

    assert comparison_problems("Verdict for buys: Worse than your usual. 买入的结论：比平时好。Better than your usual.") == []
    assert comparison_problems("This went better; the sells did worse and beat nothing.") == ["beat", "better", "worse"]
    assert comparison_problems("upbeat, lowered, betterment") == []  # whole words only
    assert comparison_problems("这次低于平时，也不如上次，跑输了。") == ["不如", "低于", "跑输"]


def test_the_new_rules_are_in_both_instructions_and_the_old_ones_stay():
    from ledger_mirror.agents.summarizer import SYSTEM, WRITE_IN

    assert "Write two sentences, three at most." in SYSTEM and "3–5" not in SYSTEM and "2–3" not in SYSTEM  # 第五节 S-9
    for rule in ("1. Use only the numbers and words in the fact sheet. Add nothing.", "2. Never tell the trader what to do.",
                 "4. If the fact sheet says there are no similar past moments, say so in one sentence.", "5. End without any closing advice or encouragement."):
        assert rule in SYSTEM
    assert "no opening line and no closing line" in SYSTEM and '"better", "worse", "higher", "lower", "outperform" or "beat"' in SYSTEM
    assert "Write no number at all" in SYSTEM and "Do not say how far ahead the light looks, in any words" in SYSTEM and '"a month later"' not in SYSTEM  # S-14
    assert "never write field names such as valence or arousal" in SYSTEM
    for words in ("写 2 句，最多 3 句", "用「你」", "不要写开头语", "「程序结束」", "不要用「更好」「更差」", "一个数字都不写", "不要提灯看多久以后", "不要写 valence、arousal"):
        assert words in WRITE_IN["zh-CN"]
    assert "「一个月后」" not in WRITE_IN["zh-CN"]  # S-14
    assert "只写 2～3 句" not in WRITE_IN["zh-CN"] and "你写的每个数字都必须是事实单里有的" not in WRITE_IN["zh-CN"]


def test_s14_no_example_word_is_left_in_what_the_model_reads():
    """55B S-14: the model copied the examples into its first sentence ("觉得会涨" with no expectation, "凭感觉" for a plan,
    "一个月后" for three months, "股票" for a coin). No example word is left in the instructions, the Chinese line or the
    rewrite requests; instead: only the fields the sheet lists, nothing of the others, no horizon, coins not stocks."""
    from ledger_mirror.agents.summarizer import SYSTEM, WRITE_IN, problems_message

    rewrites = problems_message("你平时的买入 376 次中有 376 次正确。一。二。三。", "Verdict for buys: worse than your usual.")
    assert "wrote numbers (376, 376)" in rewrites and "had 4 sentences" in rewrites
    examples = ("心里慌", "凭感觉", "觉得会涨", "uneasy", "hunch", "expecting a rise", "for example", "比如", "例如", *WHEN.values(), *WHEN_ZH.values())
    for said in (SYSTEM, WRITE_IN["zh-CN"], rewrites):
        assert [words for words in examples if words in said.lower()] == []
    assert "say only the fields the fact sheet lists" in SYSTEM and "a field the fact sheet does not list, do not mention at all" in SYSTEM
    assert "These are crypto coins: never call them stocks or shares." in SYSTEM
    for words in ("只说事实单第一行写到的那几格", "事实单里没写到的格子，一个字都不要提", "不要说「股票」", "不要提灯看多久以后的价格，用什么说法都不要提"):
        assert words in WRITE_IN["zh-CN"]


# ---------------------------------------------------------------- 55B 第五节 S-9: no number, three sentences at most (a scripted model)


def test_s9_a_count_is_stopped_even_when_the_paragraph_is_otherwise_plain(monkeypatch):
    result, prompts = look_51d(monkeypatch, ["你平时的买入 376 次中有 376 次正确。像这样的买入比平时差。"], "zh-CN")
    assert result.source == "template" and len(prompts) == 2
    assert "Your previous draft wrote numbers (376, 376)." in prompts[1]


def test_s9_the_diarys_verdict_said_of_the_trades_is_stopped():
    """The page's case (56C 十一): the trades' light shows no clear difference, the diary's is better; the paragraph
    said the buys were better. The sheet now carries the trades' verdict only, so the verdict guard names it."""
    from ledger_mirror.agents.summarizer import problems_message, verdict_problems
    from ledger_mirror.schema import NoteFields

    look = build_look(NoteFields.model_validate({"valence": "positive", "intent": "buy"}), _book([RIGHT, WRONG] * 10, [RIGHT, WRONG] * 40))
    sheet = look.model_sheet()
    assert look.light.level == "no_difference" and "better than your usual" not in sheet
    said = "这句话被读成心情不错、想买入的时刻。你的买入比平时好。"
    assert verdict_problems(said, sheet) == ["比平时好"] and "(比平时好)" in problems_message(said, sheet)


def test_s9_four_sentences_are_stopped_three_pass(monkeypatch):
    from ledger_mirror.agents.summarizer import sentence_count, sentence_problems

    four = "这句话被读成心情不错的时刻。你想买入。看一个月后。像这样的买入比平时差。"
    assert sentence_count(four) == 4 and sentence_problems(four) == ["4"] and sentence_problems(four[: four.rindex("看")] + "像这样的买入比平时差。") == []
    result, prompts = look_51d(monkeypatch, [four], "zh-CN")
    assert result.source == "template" and "Your previous draft had 4 sentences. Write two sentences, three at most." in prompts[1]
    result, prompts = look_51d(monkeypatch, ["You felt good. You wanted to buy. Buys like this one came out worse than your usual."])
    assert result.source == "model" and len(prompts) == 1


def test_s9_a_month_later_in_words_passes_digits_do_not():
    from ledger_mirror.agents.summarizer import digit_problems

    assert digit_problems("看一个月后，四个月后；a month later, four months later") == []
    assert digit_problems("30 天后，３０天，44.5%，四成％") == ["30", "３０", "44.5", "%", "％"]


@pytest.mark.parametrize("language, clean", [("en", CLEAN_EN), ("zh-CN", CLEAN_ZH)])
def test_s9_two_clean_sentences_pass_in_either_language(monkeypatch, language, clean):
    from ledger_mirror.agents.summarizer import digit_problems, horizon_problems, sentence_count

    assert digit_problems(clean) == [] and sentence_count(clean) == 2 and horizon_problems(clean) == []  # S-14: no horizon either
    result, prompts = look_51d(monkeypatch, [clean], language)
    assert result.source == "model" and result.paragraph == clean and len(prompts) == 1


# ---------------------------------------------------------------- 55B S-14: how far ahead, in no words at all


HORIZONS_SAID = {
    "zh-CN": ("第二天", "一周后", "一个月后", "三个月后", "四个月后", "30 天后", "三十天后", "七天后", "90天之后", "几个月后", "半年后"),
    "en": ("the next day", "The next day", "a week later", "a month later", "A month later", "three months later", "four months later",
           "days later", "a day later", "a few weeks later"),
}


def test_s14_every_way_of_saying_the_horizon_is_named_and_plain_words_are_not():
    from ledger_mirror.agents.summarizer import digit_problems, horizon_problems

    for said in (*HORIZONS_SAID["zh-CN"], *HORIZONS_SAID["en"]):
        assert horizon_problems(f"像这样的买入，{said}，比平时差。") == [said], said
    for plain in (CLEAN_EN, CLEAN_ZH, "你打算拿几个月，照计划来。", "You plan to hold for months.", "一个月", "日后再说", "每天", "later that day"):
        assert horizon_problems(plain) == [], plain
    # what S-9 let through as words, not digits, S-14 stops as a horizon
    assert digit_problems("看一个月后，四个月后；a month later, four months later") == []
    assert horizon_problems("看一个月后，四个月后；a month later, four months later") == ["一个月后", "四个月后", "a month later", "four months later"]


@pytest.mark.parametrize("language, said, named", [
    ("zh-CN", "这句话被读成心情不错、想买入的时刻。三个月后，像这样的买入比平时差。", "(三个月后)"),
    ("en", "Your words read as a happy moment, ready to buy. A month later, buys like this one came out worse than your usual.", "(A month later)"),
])
def test_s14_a_horizon_is_asked_back_once_then_the_template(monkeypatch, language, said, named):
    result, prompts = look_51d(monkeypatch, [said], language)
    assert result.source == "template" and len(prompts) == 2
    assert f"Your previous draft said how far ahead {named}. Leave out how far ahead, in any words: the page shows it next to the light." in prompts[1]
    ending = {"en": "Compared by the 30-day score with all your buys: worse than your usual.", "zh-CN": "按 30 天成绩，和你所有的买入比：比平时差。"}
    assert result.paragraph.endswith(ending[language])


@pytest.mark.parametrize("language, said, clean", [
    ("zh-CN", "这句话被读成心情不错、想买入的时刻。一个月后，像这样的买入比平时差。", CLEAN_ZH),
    ("en", "Your words read as a happy moment, ready to buy. The next day, buys like this one came out worse than your usual.", CLEAN_EN),
])
def test_s14_two_clean_sentences_pass_and_a_rewrite_without_the_horizon_is_kept(monkeypatch, language, said, clean):
    result, prompts = look_51d(monkeypatch, [clean], language)
    assert result.source == "model" and result.paragraph == clean and len(prompts) == 1
    result, prompts = look_51d(monkeypatch, [said, clean], language)
    assert result.source == "model" and result.paragraph == clean and len(prompts) == 2 and "said how far ahead" in prompts[1]
