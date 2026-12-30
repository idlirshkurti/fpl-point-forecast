"""DuckDB connection and schema management."""
from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import quote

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
    source_team_id INTEGER,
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

CREATE TABLE IF NOT EXISTS historical_fixtures (
    season_fixture_key VARCHAR PRIMARY KEY,
    season VARCHAR NOT NULL,
    source_fixture_id INTEGER NOT NULL,
    source_gameweek_id INTEGER,
    team_h INTEGER,
    team_a INTEGER,
    kickoff_time TIMESTAMP,
    started BOOLEAN,
    finished BOOLEAN,
    team_h_score INTEGER,
    team_a_score INTEGER,
    source_record_json JSON,
    UNIQUE (season, source_fixture_id)
);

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

CREATE TABLE IF NOT EXISTS historical_player_fixture_stats (
    season_player_key VARCHAR NOT NULL,
    season_fixture_key VARCHAR NOT NULL,
    season VARCHAR NOT NULL,
    source_player_id INTEGER NOT NULL,
    source_fixture_id INTEGER NOT NULL,
    season_team_key VARCHAR,
    source_team_id INTEGER,
    source_team_name VARCHAR,
    season_gameweek_key VARCHAR NOT NULL,
    source_gameweek_id INTEGER NOT NULL,
    source_opponent_team_id INTEGER,
    minutes INTEGER,
    total_points INTEGER NOT NULL,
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
    goals_conceded INTEGER,
    value INTEGER,
    starts INTEGER,
    selected INTEGER,
    transfers_balance INTEGER,
    transfers_in INTEGER,
    transfers_out INTEGER,
    tackles INTEGER,
    recoveries INTEGER,
    clearances_blocks_interceptions INTEGER,
    defensive_contribution INTEGER,
    expected_goals DOUBLE,
    expected_assists DOUBLE,
    expected_goal_involvements DOUBLE,
    expected_goals_conceded DOUBLE,
    creativity DOUBLE,
    influence DOUBLE,
    threat DOUBLE,
    ict_index DOUBLE,
    xP DOUBLE,
    was_home BOOLEAN,
    source_file VARCHAR NOT NULL,
    source_row_number INTEGER NOT NULL,
    source_commit VARCHAR NOT NULL,
    source_sha256 VARCHAR NOT NULL,
    source_record_json JSON NOT NULL,
    PRIMARY KEY (season_player_key, season_fixture_key)
);

-- Fixture facts remain atomic. This view provides additive player-gameweek totals;
-- blank gameweeks intentionally have no rows here and are materialized by #7.
CREATE OR REPLACE VIEW historical_player_gameweek_stats AS
SELECT
    season,
    season_player_key,
    source_player_id,
    season_gameweek_key,
    source_gameweek_id,
    COUNT(*) AS fixture_count,
    SUM(total_points) AS total_points,
    SUM(minutes) AS minutes,
    SUM(goals_scored) AS goals_scored,
    SUM(assists) AS assists,
    SUM(clean_sheets) AS clean_sheets,
    SUM(bonus) AS bonus,
    SUM(bps) AS bps,
    SUM(yellow_cards) AS yellow_cards,
    SUM(red_cards) AS red_cards,
    SUM(saves) AS saves,
    SUM(penalties_saved) AS penalties_saved,
    SUM(penalties_missed) AS penalties_missed,
    SUM(own_goals) AS own_goals,
    SUM(goals_conceded) AS goals_conceded,
    SUM(starts) AS starts,
    SUM(transfers_balance) AS transfers_balance,
    SUM(transfers_in) AS transfers_in,
    SUM(transfers_out) AS transfers_out,
    SUM(tackles) AS tackles,
    SUM(recoveries) AS recoveries,
    SUM(clearances_blocks_interceptions) AS clearances_blocks_interceptions,
    SUM(defensive_contribution) AS defensive_contribution,
    SUM(expected_goals) AS expected_goals,
    SUM(expected_assists) AS expected_assists,
    SUM(expected_goal_involvements) AS expected_goal_involvements,
    SUM(expected_goals_conceded) AS expected_goals_conceded,
    SUM(creativity) AS creativity,
    SUM(influence) AS influence,
    SUM(threat) AS threat,
    SUM(ict_index) AS ict_index,
    SUM(xP) AS xP
FROM historical_player_fixture_stats
GROUP BY season, season_player_key, source_player_id, season_gameweek_key, source_gameweek_id;
"""


class DatabaseConfigurationError(ValueError):
    """Raised when database backend configuration is incomplete or invalid."""


class MotherDuckConnectionError(RuntimeError):
    """Raised when a configured MotherDuck database cannot be opened."""


def connect_database(
    path: str | Path = DEFAULT_DB_PATH,
    *,
    backend: str | None = None,
) -> duckdb.DuckDBPyConnection:
    """Open the configured database, preserving explicit local DuckDB paths.

    The default path follows FPL_DB_BACKEND. A non-default path is treated as an
    explicit local DuckDB target unless the caller passes backend="motherduck".
    """
    db_path = Path(path)
    selected_backend = backend
    if selected_backend is None:
        selected_backend = os.getenv("FPL_DB_BACKEND", "duckdb")
        if db_path != DEFAULT_DB_PATH:
            selected_backend = "duckdb"
    selected_backend = selected_backend.strip().lower()

    if selected_backend in {"duckdb", "local"}:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return duckdb.connect(str(db_path))

    if selected_backend != "motherduck":
        raise DatabaseConfigurationError(
            "FPL_DB_BACKEND must be 'duckdb' or 'motherduck'."
        )

    database = os.getenv("FPL_MOTHERDUCK_DATABASE", "").strip()
    token = os.getenv("MOTHERDUCK_TOKEN", "").strip()
    if not database:
        raise DatabaseConfigurationError(
            "FPL_MOTHERDUCK_DATABASE is required when FPL_DB_BACKEND=motherduck."
        )
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", database):
        raise DatabaseConfigurationError(
            "FPL_MOTHERDUCK_DATABASE must be a simple database identifier."
        )
    if not token:
        raise DatabaseConfigurationError(
            "MOTHERDUCK_TOKEN is required when FPL_DB_BACKEND=motherduck."
        )

    # MotherDuck documents token authentication through the connection URL.
    # URL-encode the secret and never include the DSN in logs or raised errors.
    dsn = f"md:{database}?motherduck_token={quote(token, safe='')}"
    try:
        return duckdb.connect(dsn)
    except Exception:
        raise MotherDuckConnectionError(
            "Could not connect to the configured MotherDuck database. "
            "Check the database name, token permissions and network access."
        ) from None


def initialize_database(
    path: str | Path = DEFAULT_DB_PATH,
    *,
    backend: str | None = None,
) -> None:
    """Create all project tables if they do not already exist."""
    with connect_database(path, backend=backend) as connection:
        connection.execute(SCHEMA)
        # Issue #3 originally required a numeric source team ID. Some early Vaastav
        # seasons do not publish teams.csv; their team names remain season-scoped keys.
        nullable = connection.execute(
            """
            SELECT is_nullable FROM information_schema.columns
            WHERE table_name = 'historical_teams' AND column_name = 'source_team_id'
            """
        ).fetchone()
        if nullable and nullable[0] == "NO":
            connection.execute(
                "ALTER TABLE historical_teams ALTER COLUMN source_team_id DROP NOT NULL"
            )
