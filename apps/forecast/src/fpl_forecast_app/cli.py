"""Forecast application CLI.

This module owns the command implementations. The root project's
fpl-forecast console script delegates here for backwards compatibility.
"""
from __future__ import annotations

from pathlib import Path

import typer

from fpl_forecast_app.dataset import build_historical_training_dataset

from fpl_data import (
    DEFAULT_DB_PATH,
    DEFAULT_HISTORICAL_RAW_DIR,
    VaastavHistoricalImporter,
    ingest_current_data,
    initialize_database,
    load_historical_player_fixture_stats,
    validate_historical_dataset,
)

app = typer.Typer(help="Fantasy Premier League forecasting tools.")
historical_app = typer.Typer(help="Acquire historical FPL season data.")
app.add_typer(historical_app, name="historical")
SEASON_OPTION = typer.Option(
    ...,
    "--season",
    help="Season to import (repeat the option to select multiple seasons, e.g. 2023-24).",
)
OUTPUT_DIR_OPTION = typer.Option(
    DEFAULT_HISTORICAL_RAW_DIR,
    "--output-dir",
    help="Directory for immutable raw snapshots.",
)
SNAPSHOT_DIR_OPTION = typer.Option(
    ...,
    "--snapshot-dir",
    help="Exact commit-pinned season directory containing manifest.json.",
)
DB_PATH_OPTION = typer.Option(
    DEFAULT_DB_PATH,
    "--db-path",
    help="DuckDB database path.",
)
SINGLE_SEASON_OPTION = typer.Option(
    ...,
    "--season",
    help="Historical season to load (e.g. 2023-24).",
)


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


@historical_app.command("list-seasons")
def historical_list_seasons() -> None:
    """List seasons available from the Vaastav historical dataset."""
    with VaastavHistoricalImporter() as importer:
        seasons = importer.list_seasons()
    typer.echo("Season  Gameweeks  Fixtures file  Teams file")
    for season in seasons:
        fixtures = "yes" if season.has_fixtures else "no"
        teams = "yes" if season.has_teams else "no"
        typer.echo(
            f"{season.season:<8} {season.gameweek_file_count:<10} "
            f"{fixtures:<14} {teams}"
        )


@historical_app.command("import")
def historical_import(
    season: list[str] = SEASON_OPTION,
    output_dir: Path = OUTPUT_DIR_OPTION,
) -> None:
    """Download selected seasons from Vaastav's public GitHub dataset."""
    with VaastavHistoricalImporter() as importer:
        result = importer.import_seasons(season, output_dir=output_dir)
    typer.echo("Historical acquisition complete:")
    for item in result["seasons"]:
        typer.echo(f"  {item['season']}: {item['files']} files -> {item['manifest']}")
    typer.echo(f"  downloaded: {result['files_downloaded']}")
    typer.echo(f"  reused: {result['files_reused']}")


@historical_app.command("load-stats")
def historical_load_stats(
    season: str = SINGLE_SEASON_OPTION,
    snapshot_dir: Path = SNAPSHOT_DIR_OPTION,
    db_path: Path = DB_PATH_OPTION,
) -> None:
    """Load fixture-grain player statistics from an acquired historical snapshot."""
    result = load_historical_player_fixture_stats(
        snapshot_dir,
        season=season,
        db_path=db_path,
    )
    typer.echo("Historical fixture statistics loaded:")
    for name in ("season", "players", "teams", "fixtures", "records", "raw_files"):
        typer.echo(f"  {name}: {result[name]}")
    typer.echo(f"  source commit: {result['source_commit']}")
    typer.echo(f"  database: {result['database']}")



@historical_app.command("build-dataset")
def historical_build_dataset(db_path: Path = DB_PATH_OPTION) -> None:
    """Build a reproducible point-in-time historical training dataset."""
    report = build_historical_training_dataset(db_path=db_path)
    typer.echo(f"Historical training dataset built: {report['rows']} rows")
    typer.echo(f"  table: {report['dataset_table']}")
    typer.echo(f"  seasons: {', '.join(report['seasons'])}")
    typer.echo(f"  prediction gameweeks: {report['gameweeks']}")
    for split, count in sorted(report["rows_by_split"].items()):
        typer.echo(f"  {split}: {count}")
    typer.echo(f"  cutoff: {report['cutoff_method']}")
    if report["skipped_seasons_without_completed_fixtures"]:
        typer.echo(
            "  skipped seasons without completed fixture metadata: "
            + ", ".join(report["skipped_seasons_without_completed_fixtures"])
        )


@historical_app.command("validate")
def historical_validate(
    season: str = SINGLE_SEASON_OPTION,
    snapshot_dir: Path = SNAPSHOT_DIR_OPTION,
    db_path: Path = DB_PATH_OPTION,
) -> None:
    """Validate imported historical data against its immutable source snapshot."""
    report = validate_historical_dataset(snapshot_dir, season=season, db_path=db_path)
    typer.echo(f"Historical data validation: {report['status'].upper()} ({season})")
    typer.echo(f"  source rows: {report['source_rows']}")
    typer.echo(f"  imported rows: {report['imported_rows']}")
    for table, count in sorted(report["table_counts"].items()):
        typer.echo(f"  {table}: {count}")
    for issue in report["errors"]:
        typer.echo(f"  ERROR [{issue['code']}]: {issue['message']}")
    for issue in report["warnings"]:
        typer.echo(f"  WARNING [{issue['code']}]: {issue['message']}")
    fields_with_nulls = sum(item["missing"] > 0 for item in report["missingness"].values())
    typer.echo(
        f"  optional-field missingness: {fields_with_nulls}/"
        f"{len(report['missingness'])} fields have null values"
    )
    if report["status"] != "passed":
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
