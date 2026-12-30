"""Build reproducible, point-in-time historical training examples.

The source does not publish historical FPL deadline timestamps or timestamped
player/fixture snapshots. This version labels its cutoff as an estimate and
uses only completed match facts available before that cutoff.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fpl_data.db import DEFAULT_DB_PATH, connect_database, initialize_database

DATASET_TABLE = "historical_training_dataset"
CUTOFF_METHOD = "earliest_fixture_kickoff_minus_90m_proxy"
RESULT_LAG_MINUTES = 150
DATASET_VERSION = "v1"

_FEATURE_COLUMNS = (
    "history_gameweeks", "last_gw_points", "last_gw_minutes",
    "points_last_3_gw_avg", "points_last_5_gw_avg",
    "minutes_last_3_gw_avg", "minutes_last_5_gw_avg",
    "goals_last_5_gw", "assists_last_5_gw", "clean_sheets_last_5_gw",
    "bonus_last_5_gw", "expected_goals_last_5_gw",
    "expected_assists_last_5_gw", "season_points_per_gw_avg",
    "season_minutes_per_gw_avg", "last_known_team_id",
    "last_opponent_team_id", "last_was_home",
)
_STAT_FIELDS = (
    "total_points", "minutes", "goals_scored", "assists", "clean_sheets",
    "bonus", "expected_goals", "expected_assists",
)


def _sum_nullable(values: list[int | float | None]) -> int | float | None:
    present = [value for value in values if value is not None]
    return sum(present) if present else None


def _mean(values: list[int | float | None]) -> float | None:
    present = [float(value) for value in values if value is not None]
    return sum(present) / len(present) if present else None


def _season_order(season: str) -> tuple[int, str]:
    try:
        return int(season[:4]), season
    except ValueError:
        return 0, season


def _split_groups(groups: list[tuple[str, int]]) -> dict[tuple[str, int], str]:
    ordered = sorted(groups, key=lambda item: (_season_order(item[0]), item[1]))
    count = len(ordered)
    if count < 3:
        raise ValueError(
            "At least three completed prediction gameweeks with eligible prior "
            "player history are required for chronological train/validation/test splits."
        )
    train_end = min(max(1, int(count * 0.70)), count - 2)
    validation_end = max(train_end + 1, min(int(count * 0.85), count - 1))
    return {
        group: (
            "train" if index < train_end
            else "validation" if index < validation_end
            else "test"
        )
        for index, group in enumerate(ordered)
    }


def _fixture_gameweeks(connection: Any, season: str) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        WITH fixture_events AS (
            SELECT season_fixture_key, season, source_gameweek_id
            FROM historical_fixtures
            WHERE season = ? AND source_gameweek_id IS NOT NULL
            UNION ALL
            SELECT season_fixture_key, season, source_gameweek_id
            FROM historical_player_fixture_stats
            WHERE season = ?
        ),
        resolved_events AS (
            SELECT season_fixture_key, season, MAX(source_gameweek_id) AS gameweek_id
            FROM fixture_events
            GROUP BY season_fixture_key, season
        )
        SELECT f.season_fixture_key,
               COALESCE(e.gameweek_id, f.source_gameweek_id) AS gameweek_id,
               f.team_h, f.team_a, f.kickoff_time, f.finished
        FROM historical_fixtures f
        LEFT JOIN resolved_events e
          ON e.season_fixture_key = f.season_fixture_key AND e.season = f.season
        WHERE f.season = ?
          AND COALESCE(e.gameweek_id, f.source_gameweek_id) IS NOT NULL
        ORDER BY gameweek_id, f.kickoff_time, f.season_fixture_key
        """,
        [season, season, season],
    ).fetchall()
    return [
        {
            "fixture_key": row[0], "gameweek_id": int(row[1]),
            "team_h": row[2], "team_a": row[3],
            "kickoff_time": row[4], "finished": row[5],
        }
        for row in rows
    ]


def _completed_gameweeks(fixtures: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    by_gameweek: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for fixture in fixtures:
        by_gameweek[fixture["gameweek_id"]].append(fixture)
    return {
        gameweek_id: {
            "kickoff": min(row["kickoff_time"] for row in rows),
            "fixture_count": len(rows),
        }
        for gameweek_id, rows in by_gameweek.items()
        if rows and all(
            row["finished"] is True and row["kickoff_time"] is not None
            for row in rows
        )
    }


def _history_for_cutoff(
    connection: Any, *, season: str, target_gameweek: int, cutoff: datetime
) -> dict[str, dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT s.season_player_key, s.source_player_id, s.source_gameweek_id,
               s.season_team_key, s.source_team_id, s.source_opponent_team_id,
               s.was_home, s.total_points, s.minutes, s.goals_scored, s.assists,
               s.clean_sheets, s.bonus, s.expected_goals, s.expected_assists,
               f.kickoff_time
        FROM historical_player_fixture_stats s
        JOIN historical_fixtures f
          ON f.season_fixture_key = s.season_fixture_key AND f.season = s.season
        WHERE s.season = ? AND s.source_gameweek_id < ?
          AND f.finished IS TRUE
          AND f.kickoff_time + (? * INTERVAL '1 minute') <= ?
        ORDER BY s.season_player_key, f.kickoff_time, s.source_fixture_id
        """,
        [season, target_gameweek, RESULT_LAG_MINUTES, cutoff],
    ).fetchall()

    player_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        player_rows[row[0]].append(
            {
                "player_id": row[1], "gameweek_id": int(row[2]),
                "team_id": row[4], "opponent_team_id": row[5], "was_home": row[6],
                "total_points": row[7], "minutes": row[8], "goals_scored": row[9],
                "assists": row[10], "clean_sheets": row[11], "bonus": row[12],
                "expected_goals": row[13], "expected_assists": row[14],
                "kickoff_time": row[15],
            }
        )

    result: dict[str, dict[str, Any]] = {}
    for player_key, facts in player_rows.items():
        by_gameweek: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for fact in facts:
            by_gameweek[fact["gameweek_id"]].append(fact)
        gameweeks = sorted(by_gameweek, reverse=True)
        per_gameweek = {
            gameweek_id: {
                field: _sum_nullable([fact[field] for fact in rows_for_week])
                for field in _STAT_FIELDS
            }
            for gameweek_id, rows_for_week in by_gameweek.items()
        }
        latest_fact = max(facts, key=lambda fact: fact["kickoff_time"])
        recent3 = [per_gameweek[gw] for gw in gameweeks[:3]]
        recent5 = [per_gameweek[gw] for gw in gameweeks[:5]]
        all_weeks = [per_gameweek[gw] for gw in gameweeks]
        result[player_key] = {
            "player_id": facts[0]["player_id"],
            "history_gameweeks": len(gameweeks),
            "last_gw_points": per_gameweek[gameweeks[0]]["total_points"],
            "last_gw_minutes": per_gameweek[gameweeks[0]]["minutes"],
            "points_last_3_gw_avg": _mean([item["total_points"] for item in recent3]),
            "points_last_5_gw_avg": _mean([item["total_points"] for item in recent5]),
            "minutes_last_3_gw_avg": _mean([item["minutes"] for item in recent3]),
            "minutes_last_5_gw_avg": _mean([item["minutes"] for item in recent5]),
            "goals_last_5_gw": _sum_nullable([item["goals_scored"] for item in recent5]),
            "assists_last_5_gw": _sum_nullable([item["assists"] for item in recent5]),
            "clean_sheets_last_5_gw": _sum_nullable(
                [item["clean_sheets"] for item in recent5]
            ),
            "bonus_last_5_gw": _sum_nullable([item["bonus"] for item in recent5]),
            "expected_goals_last_5_gw": _sum_nullable(
                [item["expected_goals"] for item in recent5]
            ),
            "expected_assists_last_5_gw": _sum_nullable(
                [item["expected_assists"] for item in recent5]
            ),
            "season_points_per_gw_avg": _mean([item["total_points"] for item in all_weeks]),
            "season_minutes_per_gw_avg": _mean([item["minutes"] for item in all_weeks]),
            "last_known_team_id": latest_fact["team_id"],
            "last_opponent_team_id": latest_fact["opponent_team_id"],
            "last_was_home": latest_fact["was_home"],
        }
    return result


def _target_outcomes(
    connection: Any, *, season: str, gameweek_id: int
) -> dict[str, dict[str, int]]:
    rows = connection.execute(
        """
        SELECT season_player_key, SUM(total_points), COUNT(DISTINCT season_fixture_key)
        FROM historical_player_fixture_stats
        WHERE season = ? AND source_gameweek_id = ?
        GROUP BY season_player_key
        """,
        [season, gameweek_id],
    ).fetchall()
    return {
        row[0]: {"target_points": int(row[1] or 0), "target_fixture_count": int(row[2])}
        for row in rows
    }


def _source_commits(connection: Any, season: str) -> str:
    rows = connection.execute(
        """
        SELECT DISTINCT source_commit FROM historical_player_fixture_stats
        WHERE season = ? ORDER BY source_commit
        """,
        [season],
    ).fetchall()
    return ",".join(row[0] for row in rows)


def _create_dataset_table(connection: Any) -> None:
    connection.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {DATASET_TABLE} (
            season VARCHAR NOT NULL,
            prediction_gameweek_id INTEGER NOT NULL,
            season_player_key VARCHAR NOT NULL,
            source_player_id INTEGER NOT NULL,
            prediction_cutoff_at TIMESTAMP NOT NULL,
            cutoff_is_estimated BOOLEAN NOT NULL,
            cutoff_method VARCHAR NOT NULL,
            target_gameweek_kickoff TIMESTAMP NOT NULL,
            history_gameweeks INTEGER NOT NULL,
            last_gw_points INTEGER,
            last_gw_minutes INTEGER,
            points_last_3_gw_avg DOUBLE,
            points_last_5_gw_avg DOUBLE,
            minutes_last_3_gw_avg DOUBLE,
            minutes_last_5_gw_avg DOUBLE,
            goals_last_5_gw INTEGER,
            assists_last_5_gw INTEGER,
            clean_sheets_last_5_gw INTEGER,
            bonus_last_5_gw INTEGER,
            expected_goals_last_5_gw DOUBLE,
            expected_assists_last_5_gw DOUBLE,
            season_points_per_gw_avg DOUBLE,
            season_minutes_per_gw_avg DOUBLE,
            last_known_team_id INTEGER,
            last_opponent_team_id INTEGER,
            last_was_home BOOLEAN,
            target_points INTEGER NOT NULL,
            target_fixture_count INTEGER NOT NULL,
            split VARCHAR NOT NULL,
            source_commits VARCHAR NOT NULL,
            dataset_version VARCHAR NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (season, prediction_gameweek_id, season_player_key)
        )
        """
    )


def build_historical_training_dataset(
    db_path: str | Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Build and persist leakage-aware player-gameweek examples for all imported seasons.

    The player universe is restricted to players with eligible prior history. Players
    first observed in the target gameweek are excluded rather than using future
    participation to infer pre-deadline eligibility.
    """
    initialize_database(db_path)
    output_rows: list[dict[str, Any]] = []
    skipped_seasons: list[str] = []
    built_groups: list[tuple[str, int]] = []

    with connect_database(db_path) as connection:
        seasons = [
            row[0] for row in connection.execute(
                "SELECT DISTINCT season FROM historical_fixtures ORDER BY season"
            ).fetchall()
        ]
        for season in seasons:
            completed = _completed_gameweeks(_fixture_gameweeks(connection, season))
            if not completed:
                skipped_seasons.append(season)
                continue
            source_commits = _source_commits(connection, season)
            for gameweek_id, metadata in sorted(completed.items()):
                cutoff = metadata["kickoff"] - timedelta(minutes=90)
                history = _history_for_cutoff(
                    connection, season=season, target_gameweek=gameweek_id, cutoff=cutoff
                )
                if not history:
                    continue
                outcomes = _target_outcomes(
                    connection, season=season, gameweek_id=gameweek_id
                )
                for player_key, features in history.items():
                    target = outcomes.get(
                        player_key, {"target_points": 0, "target_fixture_count": 0}
                    )
                    output_rows.append(
                        {
                            "season": season,
                            "prediction_gameweek_id": gameweek_id,
                            "season_player_key": player_key,
                            "source_player_id": features["player_id"],
                            "prediction_cutoff_at": cutoff,
                            "cutoff_is_estimated": True,
                            "cutoff_method": CUTOFF_METHOD,
                            "target_gameweek_kickoff": metadata["kickoff"],
                            **{field: features[field] for field in _FEATURE_COLUMNS},
                            **target,
                            "source_commits": source_commits,
                            "dataset_version": DATASET_VERSION,
                        }
                    )
                built_groups.append((season, gameweek_id))

        if not output_rows:
            raise ValueError(
                "No eligible training rows could be built. Import completed historical "
                "seasons with fixtures.csv and player-fixture statistics first."
            )

        splits = _split_groups(sorted(
            set(built_groups), key=lambda item: (_season_order(item[0]), item[1])
        ))
        for row in output_rows:
            row["split"] = splits[(row["season"], row["prediction_gameweek_id"])]

        _create_dataset_table(connection)
        columns = [
            "season", "prediction_gameweek_id", "season_player_key", "source_player_id",
            "prediction_cutoff_at", "cutoff_is_estimated", "cutoff_method",
            "target_gameweek_kickoff", *_FEATURE_COLUMNS, "target_points",
            "target_fixture_count", "split", "source_commits", "dataset_version",
        ]
        placeholders = ", ".join(["?"] * len(columns))
        connection.execute("BEGIN TRANSACTION")
        try:
            connection.execute(f"DELETE FROM {DATASET_TABLE}")
            connection.executemany(
                f"INSERT INTO {DATASET_TABLE} ({', '.join(columns)}) VALUES ({placeholders})",
                [[row[column] for column in columns] for row in output_rows],
            )
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise

    split_counts: dict[str, int] = defaultdict(int)
    season_counts: dict[str, int] = defaultdict(int)
    for row in output_rows:
        split_counts[row["split"]] += 1
        season_counts[row["season"]] += 1
    return {
        "dataset_table": DATASET_TABLE,
        "rows": len(output_rows),
        "gameweeks": len(set(built_groups)),
        "seasons": sorted(season_counts, key=_season_order),
        "rows_by_season": dict(sorted(
            season_counts.items(), key=lambda item: _season_order(item[0])
        )),
        "rows_by_split": dict(split_counts),
        "skipped_seasons_without_completed_fixtures": skipped_seasons,
        "cutoff_method": CUTOFF_METHOD,
        "result_availability_lag_minutes": RESULT_LAG_MINUTES,
        "dataset_version": DATASET_VERSION,
    }
