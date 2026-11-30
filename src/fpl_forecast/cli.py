"""Command-line entry point."""
import typer

app = typer.Typer(help="Fantasy Premier League forecasting tools.")

@app.command()
def status() -> None:
    """Show a basic project status."""
    typer.echo("FPL forecast project initialized. Data ingestion is the next milestone.")

if __name__ == "__main__":
    app()
