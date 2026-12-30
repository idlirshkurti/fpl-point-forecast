from fpl_data.db import connect_database, initialize_database


def test_initialize_database_creates_core_tables(tmp_path):
    path = tmp_path / "test.duckdb"
    initialize_database(path)
    initialize_database(path)
    with connect_database(path) as connection:
        tables = {row[0] for row in connection.execute("SHOW TABLES").fetchall()}
        team_id_nullable = connection.execute(
            """
            SELECT is_nullable FROM information_schema.columns
            WHERE table_name = 'historical_teams' AND column_name = 'source_team_id'
            """
        ).fetchone()[0]
    assert {
        "players",
        "teams",
        "gameweeks",
        "fixtures",
        "player_gameweek_stats",
        "player_snapshots",
        "ingestion_log",
        "historical_players",
        "historical_teams",
        "historical_gameweeks",
        "historical_fixtures",
        "historical_identity_mappings",
        "historical_player_fixture_stats",
    } <= tables
    assert team_id_nullable == "YES"


def test_initialize_database_migrates_existing_historical_team_table(tmp_path):
    path = tmp_path / "legacy.duckdb"
    with connect_database(path) as connection:
        connection.execute(
            """
            CREATE TABLE historical_teams (
                season_team_key VARCHAR PRIMARY KEY,
                season VARCHAR NOT NULL,
                source_team_id INTEGER NOT NULL,
                source_team_name VARCHAR NOT NULL,
                source_short_name VARCHAR,
                normalized_name VARCHAR NOT NULL,
                UNIQUE (season, source_team_id)
            )
            """
        )
    initialize_database(path)
    with connect_database(path) as connection:
        nullable = connection.execute(
            """
            SELECT is_nullable FROM information_schema.columns
            WHERE table_name = 'historical_teams' AND column_name = 'source_team_id'
            """
        ).fetchone()[0]
    assert nullable == "YES"



def test_explicit_database_path_remains_local_when_motherduck_is_configured(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("FPL_DB_BACKEND", "motherduck")
    monkeypatch.setenv("FPL_MOTHERDUCK_DATABASE", "fpl_platform")
    monkeypatch.setenv("MOTHERDUCK_TOKEN", "not-a-real-token")
    path = tmp_path / "explicit-local.duckdb"

    with connect_database(path) as connection:
        assert connection.execute("SELECT 42").fetchone() == (42,)


def test_motherduck_requires_database_and_token(monkeypatch):
    import pytest

    from fpl_data.db import DatabaseConfigurationError

    monkeypatch.setenv("FPL_DB_BACKEND", "motherduck")
    monkeypatch.delenv("FPL_MOTHERDUCK_DATABASE", raising=False)
    monkeypatch.delenv("MOTHERDUCK_TOKEN", raising=False)

    with pytest.raises(DatabaseConfigurationError, match="FPL_MOTHERDUCK_DATABASE"):
        connect_database()

    monkeypatch.setenv("FPL_MOTHERDUCK_DATABASE", "fpl_platform")
    with pytest.raises(DatabaseConfigurationError, match="MOTHERDUCK_TOKEN"):
        connect_database()


def test_motherduck_connection_uses_encoded_environment_token(monkeypatch):
    import fpl_data.db as db_module

    captured = []
    sentinel = object()

    def fake_connect(dsn):
        captured.append(dsn)
        return sentinel

    monkeypatch.setattr(db_module.duckdb, "connect", fake_connect)
    monkeypatch.setenv("FPL_DB_BACKEND", "motherduck")
    monkeypatch.setenv("FPL_MOTHERDUCK_DATABASE", "fpl_platform")
    monkeypatch.setenv("MOTHERDUCK_TOKEN", "token/with?reserved&characters")

    assert connect_database() is sentinel
    assert captured == [
        "md:fpl_platform?motherduck_token=token%2Fwith%3Freserved%26characters"
    ]
