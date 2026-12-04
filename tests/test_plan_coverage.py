"""Planning follows the topic; it does not manufacture expert coverage."""
import json

from core.pipeline import ResearchPipeline


class Planner:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def think(self, prompt):
        self.calls.append(prompt)
        return next(self.responses, "")


def make_plan(responses):
    planner = Planner(responses)
    pipeline = ResearchPipeline.__new__(ResearchPipeline)
    pipeline.agents = {"comm_agent": planner}
    pipeline.steps = []
    return pipeline, planner


def test_single_expert_does_not_trigger_backfill_or_retry():
    reply = json.dumps({"angles": [{"question": "核对资料", "expert": "comm"}]})
    pipeline, planner = make_plan([reply])
    plan = pipeline._plan("文献综述")
    assert len(plan["angles"]) == 1
    assert len(planner.calls) == 1
    assert plan["angles"][0]["expert"] == "comm"


def test_invalid_response_is_retried_before_marked_fallback():
    pipeline, planner = make_plan(["invalid", "invalid"])
    plan = pipeline._plan("待研究问题")
    assert len(planner.calls) == 2
    assert plan["planner"] == "(fallback)"
    assert plan["angles"] == [{"question": "待研究问题", "expert": "comm"}]
