# ADR 0005: Create a LangGraph conversational agent application

- **Status:** Implemented
- **Date:** 2026-12-30
- **Issue:** [#12 — Create the LangGraph conversational FPL agent application](https://github.com/idlirshkurti/fpl-point-forecast/issues/12)

## Context

The shared fpl-data package and apps/forecast application are workspace members. The conversational assistant must reuse the shared data layer and remain independently installable. The first increment should be testable without paid model access or live FPL API calls.

## Decision

Add apps/agent as the fpl-agent-app uv workspace member. It owns the CLI, graph state, configuration, model construction and agent tools. It depends on fpl-data, LangChain and LangGraph; these dependencies do not leak into the data or forecast packages.

The initial graph is a small tool-calling loop:

1. A typed AgentState stores conversation messages.
2. The model node receives the system prompt and conversation history.
3. LangGraph routes tool calls to a ToolNode and returns tool results to the model.
4. The graph ends when the model returns a normal response.

The first tool reads a summary through FPLDataService; it does not query DuckDB directly. A deterministic demo model and fixture data exercise the same graph/tool route without credentials or network access.

## Configuration and interface

- FPL_AGENT_PROVIDER=openai uses langchain-openai and OPENAI_API_KEY.
- FPL_AGENT_PROVIDER=ollama uses the optional local extra and a local Ollama endpoint.
- FPL_AGENT_MODEL, FPL_AGENT_TEMPERATURE, OLLAMA_BASE_URL and FPL_DB_PATH configure the runtime.
- uv run --package fpl-agent-app fpl-agent chat --demo starts the deterministic demo.
- uv run --package fpl-agent-app fpl-agent chat starts the configured model-backed CLI.

## Out of scope

No external news search, persistent conversation checkpoints, Redis, specialist subagents, production API, deployment or LangSmith integration is added. These remain later increments after the first graph and tool contract are validated.

## Consequences

The agent can be developed and tested independently while reusing the same typed FPL data access as the forecast app. Provider integrations remain isolated to the agent package, and local Ollama is optional. Conversation history currently lives only for the lifetime of the CLI process; durable memory is deliberately deferred.
