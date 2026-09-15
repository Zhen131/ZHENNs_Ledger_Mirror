"""Agent plumbing tested without a model: a scripted stand-in answers each call."""

from __future__ import annotations

from ledger_mirror.agents.checker import exact_check, quote_in_note, unsupported_fields
from ledger_mirror.agents.client import CallRecord
from ledger_mirror.agents.pipeline import ExtractionPipeline
from ledger_mirror.evaluate import score
from ledger_mirror.schema import NoteFields

NOTE = "涨疯了，忍不住追了一点，怕错过。"


def fields(**overrides) -> NoteFields:
    base = {
        "emotion": "fomo",
        "market_view": "surging",
        "intent": "buy",
        "reason": "gut",
        "summary_en": "It surged; afraid of missing out, I chased it.",
        "evidence": [
            {"field": "emotion", "quote": "怕错过"},
            {"field": "market_view", "quote": "涨疯了"},
            {"field": "intent", "quote": "追了一点"},
            {"field": "reason", "quote": "怕错过"},
        ],
    }
    base.update(overrides)
    return NoteFields.model_validate(base)


class ScriptedModel:
    """Returns the next canned answer for each agent name; records calls."""

    def __init__(self, answers: dict[str, list[dict]]):
        self.answers = {k: list(v) for k, v in answers.items()}
        self.calls: list[CallRecord] = []
        self.model = "scripted"

    def chat_json(self, agent, system, user, schema, temperature, seed=7):
        self.calls.append(CallRecord(agent, self.model, 0.0, None, None))
        queue = self.answers[agent]
        return queue.pop(0) if len(queue) > 1 else queue[0]

    def total_seconds(self):
        return 0.0


def test_quote_matching_ignores_whitespace_and_case():
    assert quote_in_note("Buying the retest now", "buying the  retest")
    assert not quote_in_note(NOTE, "technical")
    assert not quote_in_note(NOTE, "none")
    assert not quote_in_note(NOTE, "")


def test_exact_check_flags_missing_and_fabricated_evidence():
    ok = fields()
    assert exact_check(NOTE, ok) == []
    missing = fields(evidence=[{"field": "emotion", "quote": "怕错过"}])
    problems = exact_check(NOTE, missing)
    assert any(p.startswith("market_view:") for p in problems)
    fabricated = fields(evidence=[{"field": "emotion", "quote": "greedy"}])
    assert any("does not appear" in p for p in exact_check(NOTE, fabricated))
    orphan = fields(evidence=fields().evidence + [{"field": "horizon", "quote": "涨疯了"}])
    assert any("value is unstated" in p for p in exact_check(NOTE, orphan))


def test_unsupported_fields_lists_only_stated_fields_without_verbatim_quote():
    partial = fields(evidence=[{"field": "emotion", "quote": "怕错过"}])
    assert unsupported_fields(NOTE, partial) == ["market_view", "intent", "reason"]


def test_with_field_unstated_removes_value_and_evidence():
    dropped = fields().with_field_unstated("reason")
    assert dropped.reason.value == "unstated"
    assert dropped.evidence_for("reason") is None
    assert "reason" not in dropped.stated_fields()


def test_pipeline_repairs_missing_evidence_then_accepts():
    first = fields(evidence=[{"field": "emotion", "quote": "怕错过"}]).model_dump()
    model = ScriptedModel(
        {
            "extractor": [
                first,
                {"repairs": [
                    {"field": "market_view", "quote": "涨疯了"},
                    {"field": "intent", "quote": "追了一点"},
                    {"field": "reason", "quote": "none"},
                ]},
            ],
            "checker": [{"supported": True, "reason": "fine"}],
        }
    )
    run = ExtractionPipeline(model, max_rounds=2).run(NOTE)
    assert run.accepted and run.rounds == 1
    assert run.repaired == ["market_view", "intent", "reason"]
    assert run.dropped == ["reason"]
    assert run.fields.reason.value == "unstated"
    assert run.fields.evidence_for("market_view") == "涨疯了"


def test_pipeline_drops_fields_the_checker_keeps_rejecting():
    model = ScriptedModel(
        {
            "extractor": [fields().model_dump()],
            "checker": [{"supported": False, "reason": "not justified"}],
        }
    )
    run = ExtractionPipeline(model, max_rounds=2).run(NOTE)
    assert not run.accepted and run.rounds == 2
    assert run.fields.stated_fields() == []
    assert set(run.dropped) == {"emotion", "market_view", "intent", "reason"}


def test_score_counts_gold_pairs():
    gold = {"t1": {"emotion": ["fomo"], "reason": ["gut"], "forced": [False]}, "t2": {"emotion": ["calm"]}}
    result = score({"t1": fields()}, gold)
    assert (result.checked, result.correct) == (3, 3)
    assert result.per_field["emotion"] == [1, 1]
