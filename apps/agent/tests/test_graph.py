import json

from langchain_core.messages import HumanMessage

from fpl_agent_app.config import AgentConfig
from fpl_agent_app.graph import build_graph, open_graph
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


def test_sqlite_checkpoint_resumes_thread_after_graph_reopen(tmp_path) -> None:
    config = AgentConfig(demo=True, checkpoint_path=tmp_path / "agent.sqlite")
    thread_config = {"configurable": {"thread_id": "persistent-test-thread"}}

    with open_graph(config) as graph:
        first = graph.invoke(
            {"messages": [HumanMessage(content="Summarize the FPL data.")]}, thread_config
        )
        assert len([m for m in first["messages"] if isinstance(m, HumanMessage)]) == 1

    with open_graph(config) as graph:
        resumed = graph.invoke(
            {"messages": [HumanMessage(content="And remind me what kind of data this is?")]},
            thread_config,
        )

    assert len([m for m in resumed["messages"] if isinstance(m, HumanMessage)]) == 2
    assert len(resumed["messages"]) > len(first["messages"])
    assert "demo data, not a live FPL feed" in resumed["messages"][-1].content
