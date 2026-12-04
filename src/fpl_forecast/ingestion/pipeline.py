"""Ingest current FPL reference data and preserve raw source snapshots."""
from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fpl_forecast.api import FPLClient, save_snapshot
from fpl_forecast.db import DEFAULT_DB_PATH, connect_database, initialize_database

RAW_DIR = Path("data/raw")


def _as_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)


def _log_ingestion(
    connection: Any,
    *,
    endpoint: str,
    collected_at: datetime,
    payload_hash: str,
    record_count: int,
    payload_path: Path,
) -> None:
    connection.execute(
        """INSERT INTO ingestion_log
        (ingestion_id, source_name, endpoint, collected_at, http_status,
         payload_hash, record_count, schema_version, payload_path)
        VALUES (?, 'official_fpl_api', ?, ?, 200, ?, ?, '1', ?)""",
        [str(uuid.uuid4()), endpoint, collected_at, payload_hash, record_count, str(payload_path)],
    )


def ingest_current_data(
    db_path: str | Path = DEFAULT_DB_PATH,
    raw_dir: str | Path = RAW_DIR,
    client: FPLClient | None = None,
) -> dict[str, int]:
    """Fetch bootstrap and fixtures, save raw snapshots, and upsert DuckDB dimensions."""
    initialize_database(db_path)
    owns_client = client is None
    api = client or FPLClient()
    collected_at = datetime.now(UTC).replace(tzinfo=None)
    try:
        bootstrap = api.bootstrap()
        fixtures = api.fixtures()
        bootstrap_path, bootstrap_hash = save_snapshot(bootstrap, raw_dir, "bootstrap-static")
        fixtures_path, fixtures_hash = save_snapshot(fixtures, raw_dir, "fixtures")

        with connect_database(db_path) as connection:
            connection.execute("BEGIN TRANSACTION")
            try:
                for team in bootstrap["teams"]:
                    connection.execute(
                        """INSERT OR REPLACE INTO teams
                        (team_id, team_name, short_name, strength) VALUES (?, ?, ?, ?)""",
                        [team["id"], team["name"], team["short_name"], team.get("strength")],
                    )

                for event in bootstrap["events"]:
                    connection.execute(
                        """INSERT OR REPLACE INTO gameweeks
                        (gameweek_id, name, deadline_time, finished, is_current, is_next)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                        [
                            event["id"],
                            event.get("name"),
                            _as_datetime(event.get("deadline_time")),
                            event.get("finished"),
                            event.get("is_current"),
                            event.get("is_next"),
                        ],
                    )

                next_gameweek = next(
                    (event["id"] for event in bootstrap["events"] if event.get("is_next")),
                    None,
                )
                for player in bootstrap["elements"]:
                    connection.execute(
                        """INSERT OR REPLACE INTO players
                        (player_id, first_name, second_name, web_name, team_id, position_id,
                         now_cost, status, chance_of_playing_next_round, minutes, total_points,
                         updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        [
                            player["id"],
                            player.get("first_name"),
                            player.get("second_name"),
                            player.get("web_name"),
                            player.get("team"),
                            player.get("element_type"),
                            player.get("now_cost"),
                            player.get("status"),
                            player.get("chance_of_playing_next_round"),
                            player.get("minutes"),
                            player.get("total_points"),
                            collected_at,
                        ],
                    )
                    connection.execute(
                        """INSERT OR REPLACE INTO player_snapshots
                        (player_id, captured_at, gameweek_id, payload) VALUES (?, ?, ?, ?::JSON)""",
                        [player["id"], collected_at, next_gameweek, json.dumps(player)],
                    )

                for fixture in fixtures:
                    connection.execute(
                        """INSERT OR REPLACE INTO fixtures
                        (fixture_id, gameweek_id, team_h, team_a, kickoff_time, finished,
                         team_h_score, team_a_score, team_h_difficulty, team_a_difficulty)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        [
                            fixture["id"],
                            fixture.get("event"),
                            fixture.get("team_h"),
                            fixture.get("team_a"),
                            _as_datetime(fixture.get("kickoff_time")),
                            fixture.get("finished"),
                            fixture.get("team_h_score"),
                            fixture.get("team_a_score"),
                            fixture.get("team_h_difficulty"),
                            fixture.get("team_a_difficulty"),
                        ],
                    )

                _log_ingestion(
                    connection,
                    endpoint="bootstrap-static",
                    collected_at=collected_at,
                    payload_hash=bootstrap_hash,
                    record_count=len(bootstrap["elements"]),
                    payload_path=bootstrap_path,
                )
                _log_ingestion(
                    connection,
                    endpoint="fixtures",
                    collected_at=collected_at,
                    payload_hash=fixtures_hash,
                    record_count=len(fixtures),
                    payload_path=fixtures_path,
                )
                connection.execute("COMMIT")
            except Exception:
                connection.execute("ROLLBACK")
                raise
        return {
            "players": len(bootstrap["elements"]),
            "teams": len(bootstrap["teams"]),
            "gameweeks": len(bootstrap["events"]),
            "fixtures": len(fixtures),
        }
    finally:
        if owns_client:
            api.close()
