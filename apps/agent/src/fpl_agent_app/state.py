"""Typed state shared by nodes in the conversational graph."""
from __future__ import annotations

from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    """Conversation messages; LangGraph appends node updates via add_messages."""

    messages: Annotated[list[AnyMessage], add_messages]
