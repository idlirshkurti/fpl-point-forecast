"""Deterministic regression tests for agent evaluation dimensions."""

import json
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from fpl_agent_app.evaluation import evaluate_cases


CASES_PATH = Path(__file__).parents[1] / "evals" / "cases.json"


class FixtureGraph:
    def __init__(self, behaviors):
        self.behaviors = behaviors

    def invoke(self, state, config):
        prompt = state["messages"][0].content
        behavior = self.behaviors[prompt]
        tool_name = behavior["tool_name"]
        answer = behavior["answer"]
        return {
            "messages": [
                HumanMessage(content=prompt),
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": tool_name,
                            "args": {},
                            "id": "fixture-call-1",
                            "type": "tool_call",
                        }
                    ],
                ),
                ToolMessage(content="deterministic fixture evidence", tool_call_id="fixture-call-1"),
                AIMessage(content=answer),
            ]
        }


def test_labelled_evaluation_scores_tool_selection_and_grounding_separately():
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    graph = FixtureGraph(
        {
            cases[0]["prompt"]: {
                "tool_name": "fpl_list_players",
                "answer": "Player One plays for Team One.",
            },
            cases[1]["prompt"]: {
                "tool_name": "fpl_compare_players",
                "answer": (
                    "Player One and Player Two have different recent gameweeks. "
                    "Player One will definitely score."
                ),
            },
        }
    )

    results = evaluate_cases(graph, cases)

    assert results[0]["tool_selection_passed"] is False
    assert results[0]["answer_grounding_passed"] is True
    assert results[1]["tool_selection_passed"] is True
    assert results[1]["answer_grounding_passed"] is False
    assert results[1]["unsupported_claims"] == ["will definitely score"]
