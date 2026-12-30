"""Forecast application CLI.

This module owns the command implementations. The root project's
fpl-forecast console script delegates here for backwards compatibility.
"""
from __future__ import annotations

import typer

from fpl_data import DEFAULT_DB_PATH, ingest_current_data, initialize_database

app = typer.Typer(help="Fantasy Premier League forecasting tools.")


@app.command()
def status() -> None:
    """Show project and database status."""
    typer.echo(f"FPL Point Forecast | database: {DEFAULT_DB_PATH}")


@app.command("init-db")
def init_db() -> None:
    """Create the local DuckDB schema."""
    initialize_database()
    typer.echo(f"Initialized {DEFAULT_DB_PATH}")


@app.command()
def ingest() -> None:
    """Fetch current players, teams, gameweeks and fixtures from the FPL API."""
    counts = ingest_current_data()
    typer.echo("Ingestion complete:")
    for name, count in counts.items():
        typer.echo(f"  {name}: {count}")


if __name__ == "__main__":
    app()
