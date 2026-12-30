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
