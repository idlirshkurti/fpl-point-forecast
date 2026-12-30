"""Interactive command-line interface for the FPL agent."""
from __future__ import annotations

import typer
from langchain_core.messages import AnyMessage, HumanMessage

from fpl_agent_app.config import AgentConfig
from fpl_agent_app.graph import build_graph

app = typer.Typer(help="Chat with the Fantasy Premier League assistant.")


@app.command()
def chat(
    demo: bool = typer.Option(
        False,
        "--demo",
        help="Use deterministic sample data; no model credentials or network needed.",
    ),
) -> None:
    """Start a conversation. Enter 'exit' or 'quit' to finish."""
    config = AgentConfig.from_env(demo=demo)
    graph = build_graph(config)
    messages: list[AnyMessage] = []
    typer.echo("FPL assistant ready. Type 'exit' or 'quit' to stop.")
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
        result = graph.invoke({"messages": [*messages, HumanMessage(content=prompt)]})
        messages = result["messages"]
        typer.echo(f"Assistant: {messages[-1].content}")


if __name__ == "__main__":
    app()
