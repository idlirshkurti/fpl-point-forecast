"""Interactive command-line interface for the FPL agent."""

from __future__ import annotations

import typer
from langchain_core.messages import HumanMessage

from fpl_agent_app.config import AgentConfig
from fpl_agent_app.graph import open_graph

app = typer.Typer(help="Chat with the Fantasy Premier League assistant.")


@app.command()
def chat(
    demo: bool = typer.Option(
        False,
        "--demo",
        help="Use deterministic sample data; no model credentials or network needed.",
    ),
    thread_id: str = typer.Option(
        "default",
        "--thread-id",
        help="Stable conversation ID. Reuse it to resume the same conversation.",
    ),
) -> None:
    """Start or resume a conversation. Enter 'exit' or 'quit' to finish."""
    if not thread_id.strip():
        raise typer.BadParameter("thread-id must not be empty")

    config = AgentConfig.from_env(demo=demo)
    typer.echo(f"FPL assistant ready. Conversation: {thread_id}")
    typer.echo("Type 'exit' or 'quit' to stop.")

    with open_graph(config) as graph:
        while True:
            try:
                prompt = typer.prompt("You")
            except (EOFError, KeyboardInterrupt):
                typer.echo("\nGoodbye.")
                break
            if prompt.strip().lower() in {"exit", "quit"}:
                typer.echo("Goodbye.")
                break
            if not prompt.strip():
                continue
            result = graph.invoke(
                {"messages": [HumanMessage(content=prompt)]},
                {"configurable": {"thread_id": thread_id}},
            )
            typer.echo(f"Assistant: {result['messages'][-1].content}")


if __name__ == "__main__":
    app()
