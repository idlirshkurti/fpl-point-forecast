"""DuckDB initialization and schema management."""
from pathlib import Path
import duckdb

SCHEMA = """
CREATE TABLE IF NOT EXISTS ingestion_log (
  ingestion_id VARCHAR PRIMARY KEY, source VARCHAR NOT NULL, endpoint VARCHAR NOT NULL,
  fetched_at TIMESTAMP NOT NULL, status VARCHAR NOT NULL, row_count INTEGER,
  payload_path VARCHAR, error VARCHAR
);
CREATE TABLE IF NOT EXISTS players (
  player_id INTEGER PRIMARY KEY, first_name VARCHAR, second_name VARCHAR, web_name VARCHAR,
  team_id INTEGER, element_type INTEGER, now_cost INTEGER, status VARCHAR, updated_at TIMESTAMP
);
CREATE TABLE IF NOT EXISTS teams (team_id INTEGER PRIMARY KEY, name VARCHAR, short_name VARCHAR);
CREATE TABLE IF NOT EXISTS gameweeks (
  gameweek_id INTEGER PRIMARY KEY, name VARCHAR, deadline_time TIMESTAMP,
  finished BOOLEAN, is_current BOOLEAN, is_next BOOLEAN
);
CREATE TABLE IF NOT EXISTS fixtures (
  fixture_id INTEGER PRIMARY KEY, gameweek_id INTEGER, team_h INTEGER, team_a INTEGER,
  kickoff_time TIMESTAMP, finished BOOLEAN, team_h_score INTEGER, team_a_score INTEGER
);
CREATE TABLE IF NOT EXISTS player_gameweek_stats (
  player_id INTEGER, fixture_id INTEGER, gameweek_id INTEGER, minutes INTEGER,
  total_points INTEGER, goals_scored INTEGER, assists INTEGER, clean_sheets INTEGER,
  bonus INTEGER, bps INTEGER, yellow_cards INTEGER, red_cards INTEGER,
  saves INTEGER, penalties_saved INTEGER, penalties_missed INTEGER, own_goals INTEGER,
  value INTEGER, was_home BOOLEAN, opponent_team INTEGER,
  PRIMARY KEY(player_id, fixture_id)
);
CREATE TABLE IF NOT EXISTS player_snapshots (
  player_id INTEGER, captured_at TIMESTAMP, gameweek_id INTEGER, payload JSON,
  PRIMARY KEY(player_id, captured_at)
);
"""

def initialize_database(path: str | Path = "data/fpl.duckdb") -> None:
    """Create database directories and baseline tables."""
    db_path = Path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(db_path)) as conn:
        conn.execute(SCHEMA)
