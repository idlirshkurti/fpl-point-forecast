from fpl_data.db import connect_database, initialize_database


def test_initialize_database_creates_core_tables(tmp_path):
    path = tmp_path / "test.duckdb"
    initialize_database(path)
    with connect_database(path) as connection:
        tables = {row[0] for row in connection.execute("SHOW TABLES").fetchall()}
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
        "historical_identity_mappings",
    } <= tables
