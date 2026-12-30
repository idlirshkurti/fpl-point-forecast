"""Tests for the forecast application's command-line interface."""
from __future__ import annotations

from typer.testing import CliRunner

import fpl_forecast_app.cli as cli
from fpl_forecast.cli import app as compatibility_app

runner = CliRunner()


def test_root_cli_import_is_compatible() -> None:
    assert compatibility_app is cli.app


def test_status_reports_default_database() -> None:
    result = runner.invoke(cli.app, ["status"])

    assert result.exit_code == 0
    assert str(cli.DEFAULT_DB_PATH) in result.output


def test_init_db_initializes_schema(monkeypatch) -> None:
    initialized = False

    def fake_initialize_database() -> None:
        nonlocal initialized
        initialized = True

    monkeypatch.setattr(cli, "initialize_database", fake_initialize_database)
    result = runner.invoke(cli.app, ["init-db"])

    assert result.exit_code == 0
    assert initialized
    assert "Initialized" in result.output


def test_ingest_reports_collection_counts(monkeypatch) -> None:
    monkeypatch.setattr(
        cli, "ingest_current_data", lambda: {"players": 10, "teams": 20, "fixtures": 30}
    )
    result = runner.invoke(cli.app, ["ingest"])

    assert result.exit_code == 0
    assert "players: 10" in result.output
    assert "teams: 20" in result.output
    assert "fixtures: 30" in result.output


def test_historical_commands_are_registered() -> None:
    result = runner.invoke(cli.app, ["historical", "--help"])

    assert result.exit_code == 0
    assert "list-seasons" in result.output
    assert "import" in result.output
    assert "load-stats" in result.output
    assert "build-dataset" in result.output
