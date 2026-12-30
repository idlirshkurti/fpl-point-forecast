"""Small deterministic evaluation harness for tool choice and answer grounding."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage


def evaluate_cases(
    graph: Any,
    cases: Iterable[Mapping[str, Any]],
    *,
    thread_id_prefix: str = "evaluation",
) -> list[dict[str, Any]]:
    """Run labelled cases and score tool selection separately from answer grounding.

    Grounding checks are lexical regression checks against labelled facts and
    forbidden claims. They are not a semantic proof or an LLM-as-judge.
    """
    results: list[dict[str, Any]] = []
    for case in cases:
        case_id = str(case["id"])
        result = graph.invoke(
            {"messages": [HumanMessage(content=str(case["prompt"]))]},
            {"configurable": {"thread_id": f"{thread_id_prefix}:{case_id}"}},
        )
        messages = result["messages"]
        actual_tools = [
            call["name"]
            for message in messages
            if isinstance(message, AIMessage)
            for call in message.tool_calls
        ]
        expected_tools = list(case.get("expected_tool_names", []))
        answer = str(messages[-1].content)
        answer_folded = answer.casefold()
        required_facts = list(case.get("required_answer_facts", []))
        forbidden_claims = list(case.get("forbidden_answer_claims", []))
        missing_facts = [fact for fact in required_facts if fact.casefold() not in answer_folded]
        unsupported_claims = [
            claim for claim in forbidden_claims if claim.casefold() in answer_folded
        ]
        tool_selection_passed = actual_tools == expected_tools
        answer_grounding_passed = not missing_facts and not unsupported_claims
        results.append(
            {
                "case_id": case_id,
                "actual_tool_names": actual_tools,
                "expected_tool_names": expected_tools,
                "tool_selection_passed": tool_selection_passed,
                "missing_answer_facts": missing_facts,
                "unsupported_claims": unsupported_claims,
                "answer_grounding_passed": answer_grounding_passed,
                "passed": tool_selection_passed and answer_grounding_passed,
            }
        )
    return results
