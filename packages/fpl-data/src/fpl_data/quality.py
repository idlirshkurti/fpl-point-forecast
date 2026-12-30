"""Deterministic quality checks for imported historical FPL seasons."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from pathlib import Path
from typing import Any

from fpl_data.db import DEFAULT_DB_PATH, connect_database

_GAMEWEEK_FILE = re.compile(r"^gws/gw(?P<gameweek>\d+)\.csv$")
_STAT_FIELDS = (
    "minutes", "total_points", "goals_scored", "assists", "clean_sheets", "bonus",
    "bps", "yellow_cards", "red_cards", "saves", "penalties_saved", "penalties_missed",
    "own_goals", "goals_conceded", "value", "starts", "selected", "transfers_balance",
    "transfers_in", "transfers_out", "tackles", "recoveries",
    "clearances_blocks_interceptions", "defensive_contribution", "expected_goals",
    "expected_assists", "expected_goal_involvements", "expected_goals_conceded",
    "creativity", "influence", "threat", "ict_index", "xP",
)
_REQUIRED_COLUMNS = {
    "historical_players": {"season_player_key", "season", "source_player_id"},
    "historical_teams": {"season_team_key", "season", "source_team_id"},
    "historical_gameweeks": {"season_gameweek_key", "season", "source_gameweek_id"},
    "historical_fixtures": {"season_fixture_key", "season", "source_fixture_id"},
    "historical_player_fixture_stats": {
        "season_player_key", "season_fixture_key", "season", "source_player_id",
        "source_fixture_id", "season_gameweek_key", "source_gameweek_id",
        "total_points", "source_file", "source_row_number", "source_commit",
        "source_sha256", "source_record_json",
    },
}
_EXPECTED_TYPES = {
    ("historical_player_fixture_stats", "season"): "VARCHAR",
    ("historical_player_fixture_stats", "total_points"): "INTEGER",
    ("historical_player_fixture_stats", "minutes"): "INTEGER",
    ("historical_player_fixture_stats", "expected_goals"): "DOUBLE",
}
_KEY_CHECKS = {
    "historical_players": ("season_player_key",),
    "historical_teams": ("season_team_key",),
    "historical_gameweeks": ("season_gameweek_key",),
    "historical_fixtures": ("season_fixture_key",),
    "historical_player_fixture_stats": ("season_player_key", "season_fixture_key"),
}


def _issue(message: str, *, severity: str = "error", code: str) -> dict[str, str]:
    return {"severity": severity, "code": code, "message": message}


def _source_row_counts(
    snapshot: Path, season: str, errors: list[dict[str, str]]
) -> dict[str, int]:
    """Verify manifest hashes and count logical records in every gameweek CSV."""
    try:
        manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(_issue(f"Cannot read manifest.json: {exc}", code="manifest_unreadable"))
        return {}

    if manifest.get("season") != season:
        errors.append(
            _issue(
                f"Snapshot season {manifest.get('season')!r} does not match {season!r}.",
                code="season_mismatch",
            )
        )
    entries = manifest.get("files")
    if not isinstance(entries, list):
        errors.append(_issue("Manifest files must be a list.", code="manifest_invalid"))
        return {}

    counts: dict[str, int] = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            errors.append(_issue("Manifest contains an invalid file entry.", code="manifest_invalid"))
            continue
        relative = entry["path"]
        if not _GAMEWEEK_FILE.fullmatch(relative):
            continue
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts:
            errors.append(_issue(f"Unsafe manifest path {relative!r}.", code="manifest_path"))
            continue
        try:
            content = (snapshot / path).read_bytes()
        except OSError:
            errors.append(_issue(f"Missing source file {relative}.", code="source_file_missing"))
            continue
        if hashlib.sha256(content).hexdigest() != entry.get("sha256"):
            errors.append(_issue(f"SHA-256 mismatch for {relative}.", code="source_hash_mismatch"))
            continue
        try:
            reader = csv.DictReader(
                io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True
            )
            if not reader.fieldnames or not {
                "element", "fixture", "total_points"
            } <= set(reader.fieldnames):
                errors.append(
                    _issue(
                        f"{relative} is missing required columns element, fixture, total_points.",
                        code="source_columns_missing",
                    )
                )
                continue
            rows = list(reader)
            if any(None in row or any(value is None for value in row.values()) for row in rows):
                errors.append(
                    _issue(f"{relative} contains malformed row widths.", code="source_row_width")
                )
                continue
            counts[relative] = len(rows)
        except (UnicodeDecodeError, csv.Error) as exc:
            errors.append(_issue(f"Cannot parse {relative}: {exc}", code="source_csv_invalid"))

    if not counts:
        errors.append(_issue("Manifest contains no readable gameweek CSV files.", code="no_gameweeks"))
    return counts


def validate_historical_dataset(
    snapshot_dir: str | Path,
    *,
    season: str,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Validate source provenance, normalized references, ranges and row counts.

    Missing optional statistics are reported descriptively and never fail validation
    by themselves. Structural inconsistencies and source/import count mismatches fail.
    """
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    source_counts = _source_row_counts(Path(snapshot_dir), season, errors)
    source_total = sum(source_counts.values())
    counts: dict[str, int] = {}
    missingness: dict[str, dict[str, float | int]] = {}
    imported_by_file: dict[str, int] = {}

    with connect_database(db_path) as connection:
        existing = {
            row[0]
            for row in connection.execute(
                "SELECT table_name FROM information_schema.tables"
            ).fetchall()
        }
        missing_tables = sorted(set(_REQUIRED_COLUMNS) - existing)
        for table in missing_tables:
            errors.append(_issue(f"Required table {table} is missing.", code="table_missing"))

        if not missing_tables:
            table_columns: dict[str, dict[str, str]] = {}
            for table, required in _REQUIRED_COLUMNS.items():
                columns = {
                    row[0]: row[1]
                    for row in connection.execute(
                        "SELECT column_name, data_type FROM information_schema.columns "
                        "WHERE table_name = ?",
                        [table],
                    ).fetchall()
                }
                table_columns[table] = columns
                absent = sorted(required - set(columns))
                if absent:
                    errors.append(
                        _issue(
                            f"{table} is missing required columns: {', '.join(absent)}.",
                            code="columns_missing",
                        )
                    )

            for (table, column), expected in _EXPECTED_TYPES.items():
                actual = table_columns[table].get(column)
                if actual is not None and actual.upper() != expected:
                    errors.append(
                        _issue(
                            f"{table}.{column} has type {actual}; expected {expected}.",
                            code="column_type_mismatch",
                        )
                    )

            for table, keys in _KEY_CHECKS.items():
                key_sql = ", ".join(keys)
                duplicates = connection.execute(
                    f"SELECT COUNT(*) FROM (SELECT {key_sql} FROM {table} "
                    f"WHERE season = ? GROUP BY {key_sql} HAVING COUNT(*) > 1)",
                    [season],
                ).fetchone()[0]
                if duplicates:
                    errors.append(
                        _issue(
                            f"{table} contains {duplicates} duplicate key group(s) for {season}.",
                            code="duplicate_keys",
                        )
                    )

            for table in _REQUIRED_COLUMNS:
                counts[table] = connection.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE season = ?", [season]
                ).fetchone()[0]

            fact_table = "historical_player_fixture_stats"
            orphan_checks = (
                (
                    "player",
                    "LEFT JOIN historical_players p ON p.season_player_key = s.season_player_key "
                    "AND p.season = s.season WHERE p.season_player_key IS NULL",
                ),
                (
                    "fixture",
                    "LEFT JOIN historical_fixtures f ON f.season_fixture_key = "
                    "s.season_fixture_key AND f.season = s.season "
                    "WHERE f.season_fixture_key IS NULL",
                ),
                (
                    "gameweek",
                    "LEFT JOIN historical_gameweeks g ON g.season_gameweek_key = "
                    "s.season_gameweek_key AND g.season = s.season "
                    "WHERE g.season_gameweek_key IS NULL",
                ),
                (
                    "team",
                    "LEFT JOIN historical_teams t ON t.season_team_key = s.season_team_key "
                    "AND t.season = s.season WHERE s.season_team_key IS NOT NULL "
                    "AND t.season_team_key IS NULL",
                ),
            )
            for label, join_where in orphan_checks:
                found = connection.execute(
                    f"SELECT COUNT(*) FROM {fact_table} s {join_where} AND s.season = ?",
                    [season],
                ).fetchone()[0]
                if found:
                    errors.append(
                        _issue(
                            f"{found} player-fixture row(s) reference an unknown {label}.",
                            code=f"orphan_{label}",
                        )
                    )

            mismatch = connection.execute(
                """
                SELECT COUNT(*)
                FROM historical_player_fixture_stats s
                JOIN historical_fixtures f
                  ON f.season_fixture_key = s.season_fixture_key AND f.season = s.season
                WHERE s.season = ?
                  AND f.source_gameweek_id IS NOT NULL
                  AND f.source_gameweek_id <> s.source_gameweek_id
                """,
                [season],
            ).fetchone()[0]
            if mismatch:
                errors.append(
                    _issue(
                        f"{mismatch} player-fixture row(s) disagree with "
                        "fixture gameweek metadata.",
                        code="fixture_gameweek_mismatch",
                    )
                )

            invalid = connection.execute(
                """
                SELECT
                    COUNT(*) FILTER (WHERE total_points IS NULL),
                    COUNT(*) FILTER (WHERE source_player_id <= 0 OR source_fixture_id <= 0
                                      OR source_gameweek_id <= 0),
                    COUNT(*) FILTER (WHERE minutes < 0 OR minutes > 130),
                    COUNT(*) FILTER (WHERE goals_scored < 0 OR assists < 0 OR clean_sheets < 0
                                      OR bonus < 0 OR yellow_cards < 0 OR red_cards < 0
                                      OR saves < 0 OR penalties_saved < 0 OR penalties_missed < 0
                                      OR own_goals < 0 OR goals_conceded < 0 OR starts < 0
                                      OR transfers_in < 0 OR transfers_out < 0
                                      OR tackles < 0 OR recoveries < 0),
                    COUNT(*) FILTER (WHERE expected_goals < 0 OR expected_assists < 0
                                      OR expected_goal_involvements < 0
                                      OR expected_goals_conceded < 0)
                FROM historical_player_fixture_stats
                WHERE season = ?
                """,
                [season],
            ).fetchone()
            for code, value in zip(
                ("missing_points", "invalid_ids", "invalid_minutes", "negative_counts",
                 "negative_expected_metrics"),
                invalid,
                strict=True,
            ):
                if value:
                    errors.append(
                        _issue(
                            f"{value} row(s) failed the {code.replace('_', ' ')} check.",
                            code=code,
                        )
                    )

            total = counts[fact_table]
            for field in _STAT_FIELDS:
                nulls = connection.execute(
                    f"SELECT COUNT(*) FROM {fact_table} WHERE season = ? AND {field} IS NULL",
                    [season],
                ).fetchone()[0]
                percentage = round((nulls / total * 100) if total else 0.0, 1)
                missingness[field] = {
                    "missing": nulls, "total": total, "percent": percentage
                }
                if total and nulls / total > 0.5:
                    warnings.append(
                        _issue(
                            f"{field} is missing in {nulls}/{total} rows ({percentage}%); "
                            "review source coverage before using it.",
                            severity="warning",
                            code="high_missingness",
                        )
                    )

            imported_by_file = {
                row[0]: row[1]
                for row in connection.execute(
                    "SELECT source_file, COUNT(*) FROM historical_player_fixture_stats "
                    "WHERE season = ? GROUP BY source_file",
                    [season],
                ).fetchall()
            }

    for source_file, source_rows in source_counts.items():
        imported_rows = imported_by_file.get(source_file, 0)
        if source_rows != imported_rows:
            errors.append(
                _issue(
                    f"{source_file}: source has {source_rows} rows but database has "
                    f"{imported_rows}; records may be missing or imported from another snapshot.",
                    code="row_count_mismatch",
                )
            )
    extra_files = sorted(set(imported_by_file) - set(source_counts))
    if extra_files:
        errors.append(
            _issue(
                "Database contains rows from files absent in this snapshot: "
                f"{', '.join(extra_files)}.",
                code="unexpected_source_files",
            )
        )

    return {
        "season": season,
        "status": "passed" if not errors else "failed",
        "source_rows": source_total,
        "imported_rows": counts.get("historical_player_fixture_stats", 0),
        "source_files": source_counts,
        "table_counts": counts,
        "missingness": missingness,
        "errors": errors,
        "warnings": warnings,
    }
