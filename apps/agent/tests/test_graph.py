import json

from langchain_core.messages import HumanMessage

from fpl_agent_app.config import AgentConfig
from fpl_agent_app.graph import build_graph
from fpl_agent_app.tools import DEMO_OVERVIEW, build_tools


def test_demo_graph_calls_tool_and_returns_grounded_answer() -> None:
    graph = build_graph(AgentConfig(demo=True))

    result = graph.invoke({"messages": [HumanMessage(content="Summarize the FPL data.")]})

    assert "3 sample players" in result["messages"][-1].content
    assert "2 teams" in result["messages"][-1].content
    assert "demo data, not a live FPL feed" in result["messages"][-1].content
    assert any(
        getattr(message, "name", None) == "fpl_data_overview" for message in result["messages"]
    )


def test_demo_tool_is_explicitly_labelled_and_deterministic() -> None:
    tool = build_tools(AgentConfig(demo=True))[0]

    assert tool.invoke({}) == json.dumps(DEMO_OVERVIEW, sort_keys=True)
