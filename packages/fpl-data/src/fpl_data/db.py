"""DuckDB connection and schema management."""
from __future__ import annotations

from pathlib import Path

import duckdb

DEFAULT_DB_PATH = Path("data/fpl.duckdb")

SCHEMA = """
CREATE TABLE IF NOT EXISTS ingestion_log (
    ingestion_id VARCHAR PRIMARY KEY,
    source_name VARCHAR NOT NULL,
    endpoint VARCHAR NOT NULL,
    collected_at TIMESTAMP NOT NULL,
    season VARCHAR,
    gameweek_id INTEGER,
    http_status INTEGER,
    payload_hash VARCHAR,
    record_count INTEGER,
    schema_version VARCHAR,
    payload_path VARCHAR,
    error_message VARCHAR
);

CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY,
    first_name VARCHAR,
    second_name VARCHAR,
    web_name VARCHAR,
    team_id INTEGER,
    position_id INTEGER,
    now_cost INTEGER,
    status VARCHAR,
    chance_of_playing_next_round INTEGER,
    minutes INTEGER,
    total_points INTEGER,
    updated_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS teams (
    team_id INTEGER PRIMARY KEY,
    team_name VARCHAR NOT NULL,
    short_name VARCHAR NOT NULL,
    strength INTEGER
);

CREATE TABLE IF NOT EXISTS gameweeks (
    gameweek_id INTEGER PRIMARY KEY,
    name VARCHAR,
    deadline_time TIMESTAMP,
    finished BOOLEAN,
    is_current BOOLEAN,
    is_next BOOLEAN
);

CREATE TABLE IF NOT EXISTS fixtures (
    fixture_id INTEGER PRIMARY KEY,
    gameweek_id INTEGER,
    team_h INTEGER,
    team_a INTEGER,
    kickoff_time TIMESTAMP,
    finished BOOLEAN,
    team_h_score INTEGER,
    team_a_score INTEGER,
    team_h_difficulty INTEGER,
    team_a_difficulty INTEGER
);

-- Fixture grain is required to represent double gameweeks without aggregation loss.
CREATE TABLE IF NOT EXISTS player_gameweek_stats (
    season VARCHAR NOT NULL,
    player_id INTEGER NOT NULL,
    fixture_id INTEGER NOT NULL,
    gameweek_id INTEGER,
    minutes INTEGER,
    total_points INTEGER,
    goals_scored INTEGER,
    assists INTEGER,
    clean_sheets INTEGER,
    bonus INTEGER,
    bps INTEGER,
    yellow_cards INTEGER,
    red_cards INTEGER,
    saves INTEGER,
    penalties_saved INTEGER,
    penalties_missed INTEGER,
    own_goals INTEGER,
    value INTEGER,
    was_home BOOLEAN,
    opponent_team INTEGER,
    PRIMARY KEY (season, player_id, fixture_id)
);

CREATE TABLE IF NOT EXISTS player_snapshots (
    player_id INTEGER NOT NULL,
    captured_at TIMESTAMP NOT NULL,
    gameweek_id INTEGER,
    payload JSON NOT NULL,
    PRIMARY KEY (player_id, captured_at)
);

-- Historical IDs are always scoped to a season. Keep source IDs and names intact.
CREATE TABLE IF NOT EXISTS historical_players (
    season_player_key VARCHAR PRIMARY KEY,
    season VARCHAR NOT NULL,
    source_player_id INTEGER NOT NULL,
    source_first_name VARCHAR,
    source_second_name VARCHAR,
    source_web_name VARCHAR,
    normalized_name VARCHAR,
    season_team_key VARCHAR,
    UNIQUE (season, source_player_id)
);

CREATE TABLE IF NOT EXISTS historical_teams (
    season_team_key VARCHAR PRIMARY KEY,
    season VARCHAR NOT NULL,
    source_team_id INTEGER NOT NULL,
    source_team_name VARCHAR NOT NULL,
    source_short_name VARCHAR,
    normalized_name VARCHAR NOT NULL,
    UNIQUE (season, source_team_id)
);

CREATE TABLE IF NOT EXISTS historical_gameweeks (
    season_gameweek_key VARCHAR PRIMARY KEY,
    season VARCHAR NOT NULL,
    source_gameweek_id INTEGER NOT NULL,
    source_label VARCHAR NOT NULL,
    UNIQUE (season, source_gameweek_id)
);

-- Only reviewed cross-season links belong here. Unresolved rows have no canonical key.
CREATE TABLE IF NOT EXISTS historical_identity_mappings (
    entity_type VARCHAR NOT NULL,
    source_key VARCHAR NOT NULL,
    canonical_key VARCHAR,
    mapping_status VARCHAR NOT NULL,
    evidence VARCHAR NOT NULL,
    reviewed_by VARCHAR,
    reviewed_at TIMESTAMP,
    PRIMARY KEY (entity_type, source_key)
);
"""


def connect_database(path: str | Path = DEFAULT_DB_PATH) -> duckdb.DuckDBPyConnection:
    """Open the project database, creating its parent directory if necessary."""
    db_path = Path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(db_path))


def initialize_database(path: str | Path = DEFAULT_DB_PATH) -> None:
    """Create all project tables if they do not already exist."""
    with connect_database(path) as connection:
        connection.execute(SCHEMA)
