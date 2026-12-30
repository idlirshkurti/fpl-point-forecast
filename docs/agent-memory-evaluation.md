# Agent conversation persistence and evaluation

## Persistent conversation checkpoints

The agent uses LangGraph's SQLite checkpointer. It stores graph state (including
conversation messages and tool outputs) by `thread_id`; it does not replace the
FPL analytical database and does not store FPL facts as a separate memory layer.

The default local path is `data/agent-checkpoints.sqlite`. Configure another
path with `FPL_AGENT_CHECKPOINT_PATH`. On the initial Oracle VM deployment,
point this variable to a directory on the persistent boot or block volume, not
a temporary container filesystem. The same file path and thread ID allow a
conversation to resume after the process restarts.

Start or resume the default thread:

```bash
uv run --package fpl-agent-app fpl-agent chat --thread-id default
```

Create or resume a separate conversation:

```bash
uv run --package fpl-agent-app fpl-agent chat --thread-id fpl-research
```

A thread ID is a conversation identifier, not an authentication mechanism.
Before exposing the agent to multiple users, derive thread IDs from an
authenticated user/session identity and enforce authorization at the API layer.
Do not let clients select another user's thread ID.

Applications that host the graph should keep the checkpointer connection open
for the service lifetime and close it during shutdown:

```python
from langchain_core.messages import HumanMessage
from fpl_agent_app.config import AgentConfig
from fpl_agent_app.graph import open_graph

with open_graph(AgentConfig.from_env()) as graph:
    result = graph.invoke(
        {"messages": [HumanMessage(content="...")]},
        {"configurable": {"thread_id": "stable-session-id"}},
    )
```

## Backup, restore and retention

- Back up the SQLite file to a separate persistent location. Use SQLite's
  online backup API (or stop the application and make a consistent copy); do
  not copy a live database file with an ordinary file copy while writes occur.
- Restore by stopping the service, replacing the configured database file
  with the backup, and restarting the service.
- The initial implementation has no automatic expiry policy. Checkpoints
  remain until the database is intentionally removed or a retention process
  is added. Back up before any cleanup.
- The database can contain user prompts, assistant replies and tool results.
  Treat it as private application data and restrict filesystem permissions.
  Never put API keys, database tokens or other credentials in prompts. Provider
  credentials are read from environment/secret injection and are not written
  into checkpoint state.
- Historical FPL facts remain in `fpl-data`; do not use conversation history
  as a substitute for the analytical source of truth.

Example consistent backup using Python:

```python
import sqlite3

source = sqlite3.connect("data/agent-checkpoints.sqlite")
backup = sqlite3.connect("data/backups/agent-checkpoints.sqlite")
source.backup(backup)
backup.close()
source.close()
```

## Evaluation

The labelled regression set is in `apps/agent/evals/cases.json`. Run it through
`fpl_agent_app.evaluation.evaluate_cases(graph, cases)` using a graph configured
with deterministic/mock tools or a controlled model fixture.

It reports two independent dimensions:

1. **Tool selection:** actual tool-call names must match the labelled expected
   tool names.
2. **Answer grounding:** required factual snippets must appear and explicitly
   forbidden claims must not appear.

These are cheap, deterministic lexical regression checks, not semantic proof,
not a substitute for human review, and not an LLM-as-judge. Tests use fixture
graphs and do not call an LLM or external service.

LangSmith tracing is optional. To enable it, configure the standard LangChain
environment variables and supply the key through a secret manager:

```bash
export LANGSMITH_TRACING=true
export LANGSMITH_API_KEY="..."
export LANGSMITH_PROJECT=fpl-agent
```

Unset `LANGSMITH_TRACING` (or set it to `false`) to keep tracing disabled.
The agent and test suite do not require a LangSmith account. Redis is not
required for the initial deployment.
