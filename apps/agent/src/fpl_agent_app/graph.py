"""LangGraph orchestration and model-provider construction."""
from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode

from fpl_agent_app.config import AgentConfig
from fpl_agent_app.state import AgentState
from fpl_agent_app.tools import build_tools

SYSTEM_PROMPT = """You are a helpful Fantasy Premier League assistant.
Use the available FPL tools for factual claims about the connected dataset.
Clearly distinguish demo data from live data, and never invent player statistics.
If the requested data is unavailable, say so plainly."""


class DemoChatModel:
    """Tiny deterministic tool-calling model used for tests and local demos."""

    def bind_tools(self, tools: list[Any]) -> DemoChatModel:
        self._tool_names = {item.name for item in tools}
        return self

    def invoke(self, messages: list[Any]) -> AIMessage:
        tool_result = next((m for m in reversed(messages) if isinstance(m, ToolMessage)), None)
        if tool_result is None:
            tool_name = "fpl_data_overview"
            if tool_name not in self._tool_names:
                raise RuntimeError(f"Required demo tool {tool_name!r} is not registered")
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": tool_name,
                        "args": {},
                        "id": "demo-fpl-overview-1",
                        "type": "tool_call",
                    }
                ],
            )

        data = json.loads(str(tool_result.content))
        return AIMessage(
            content=(
                "The deterministic demo dataset contains "
                f"{data['players']} sample players, {data['teams']} teams, and "
                f"{data['gameweeks']} gameweeks. This is demo data, not a live FPL feed."
            )
        )


def build_chat_model(config: AgentConfig) -> Any:
    """Create the configured chat model, importing provider integrations lazily."""
    if config.provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=config.model, temperature=config.temperature)
    if config.provider == "ollama":
        try:
            from langchain_ollama import ChatOllama
        except ImportError as exc:
            raise RuntimeError(
                "Ollama support is optional. Install it with "
                "'uv sync --package fpl-agent-app --extra local'."
            ) from exc
        return ChatOllama(
            model=config.model,
            base_url=config.ollama_base_url,
            temperature=config.temperature,
        )
    raise ValueError("FPL_AGENT_PROVIDER must be 'openai' or 'ollama'")


def build_graph(config: AgentConfig) -> Any:
    """Build the main tool-calling graph for the supplied runtime config."""
    tools = build_tools(config)
    model = DemoChatModel() if config.demo else build_chat_model(config)
    model_with_tools = model.bind_tools(tools)

    def call_model(state: AgentState) -> dict[str, list[AIMessage]]:
        response = model_with_tools.invoke(
            [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
        )
        return {"messages": [response]}

    def route_after_model(state: AgentState) -> str:
        last_message = state["messages"][-1]
        return "tools" if isinstance(last_message, AIMessage) and last_message.tool_calls else END

    workflow = StateGraph(AgentState)
    workflow.add_node("agent", call_model)
    workflow.add_node("tools", ToolNode(tools))
    workflow.set_entry_point("agent")
    workflow.add_conditional_edges("agent", route_after_model, {"tools": "tools", END: END})
    workflow.add_edge("tools", "agent")
    return workflow.compile()
