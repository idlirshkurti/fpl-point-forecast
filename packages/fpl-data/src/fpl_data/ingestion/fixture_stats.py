"""Load Vaastav gameweek CSVs into fixture-grain DuckDB history.

The upstream gameweek files contain one player row per fixture. Raw CSVs remain
immutable; this module validates their manifest and records source provenance.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from fpl_data.db import DEFAULT_DB_PATH, connect_database, initialize_database
from fpl_data.normalization.historical import (
    HistoricalPlayer,
    normalize_gameweek,
    normalize_name,
    normalize_player,
    normalize_team,
)

_GAMEWEEK_FILE = re.compile(r"^gws/gw(?P<gameweek>\d+)\.csv$")
_INT_FIELDS = {
    "minutes",
    "total_points",
    "goals_scored",
    "assists",
    "clean_sheets",
    "bonus",
    "bps",
    "yellow_cards",
    "red_cards",
    "saves",
    "penalties_saved",
    "penalties_missed",
    "own_goals",
    "goals_conceded",
    "value",
    "starts",
    "selected",
    "transfers_balance",
    "transfers_in",
    "transfers_out",
    "tackles",
    "recoveries",
    "clearances_blocks_interceptions",
    "defensive_contribution",
}
_FLOAT_FIELDS = {
    "expected_goals",
    "expected_assists",
    "expected_goal_involvements",
    "expected_goals_conceded",
    "creativity",
    "influence",
    "threat",
    "ict_index",
    "xP",
}
_REQUIRED_GAMEWEEK_COLUMNS = {"element", "fixture", "total_points"}
_STAT_COLUMNS = (
    "minutes",
    "total_points",
    "goals_scored",
    "assists",
    "clean_sheets",
    "bonus",
    "bps",
    "yellow_cards",
    "red_cards",
    "saves",
    "penalties_saved",
    "penalties_missed",
    "own_goals",
    "goals_conceded",
    "value",
    "starts",
    "selected",
    "transfers_balance",
    "transfers_in",
    "transfers_out",
    "tackles",
    "recoveries",
    "clearances_blocks_interceptions",
    "defensive_contribution",
    "expected_goals",
    "expected_assists",
    "expected_goal_involvements",
    "expected_goals_conceded",
    "creativity",
    "influence",
    "threat",
    "ict_index",
    "xP",
)


class HistoricalFixtureStatsError(RuntimeError):
    """Raised when fixture-grain historical records cannot be loaded safely."""


class DuplicateHistoricalFixtureError(HistoricalFixtureStatsError):
    """Raised when a source snapshot contains duplicate player-fixture rows."""


def _parse_int(value: object, *, field: str, required: bool = False) -> int | None:
    text = "" if value is None else str(value).strip()
    if not text:
        if required:
            raise HistoricalFixtureStatsError(f"Required field {field!r} is empty")
        return None
    try:
        return int(text)
    except ValueError as exc:
        raise HistoricalFixtureStatsError(
            f"Field {field!r} must be an integer, got {value!r}"
        ) from exc


def _parse_float(value: object, *, field: str) -> float | None:
    text = "" if value is None else str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError as exc:
        raise HistoricalFixtureStatsError(
            f"Field {field!r} must be numeric, got {value!r}"
        ) from exc


def _parse_bool(value: object, *, field: str) -> bool | None:
    text = "" if value is None else str(value).strip().casefold()
    if not text:
        return None
    if text in {"true", "1"}:
        return True
    if text in {"false", "0"}:
        return False
    raise HistoricalFixtureStatsError(
        f"Field {field!r} must be true/false, got {value!r}"
    )


def _manifest_files(snapshot_dir: Path, season: str) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    manifest_path = snapshot_dir / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HistoricalFixtureStatsError(
            f"Cannot read acquisition manifest at {manifest_path}"
        ) from exc
    if manifest.get("season") != season:
        raise HistoricalFixtureStatsError(
            f"Snapshot season {manifest.get('season')!r} does not match {season!r}"
        )
    commit = manifest.get("source_commit")
    if not isinstance(commit, str) or not commit:
        raise HistoricalFixtureStatsError("Manifest is missing source_commit")
    entries = manifest.get("files")
    if not isinstance(entries, list):
        raise HistoricalFixtureStatsError("Manifest files must be a list")
    files: dict[str, dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise HistoricalFixtureStatsError("Manifest contains an invalid file entry")
        relative = entry["path"]
        if relative in files:
            raise HistoricalFixtureStatsError(f"Manifest contains duplicate path {relative!r}")
        files[relative] = entry
    gameweek_files = {path: meta for path, meta in files.items() if _GAMEWEEK_FILE.fullmatch(path)}
    if not gameweek_files:
        raise HistoricalFixtureStatsError("Snapshot manifest contains no gameweek CSV files")
    return manifest, files


def _read_verified_file(
    snapshot_dir: Path,
    relative_path: str,
    metadata: dict[str, Any],
) -> tuple[bytes, str]:
    path = Path(relative_path)
    if path.is_absolute() or ".." in path.parts:
        raise HistoricalFixtureStatsError(f"Unsafe manifest path {relative_path!r}")
    content_path = snapshot_dir / path
    try:
        content = content_path.read_bytes()
    except OSError as exc:
        raise HistoricalFixtureStatsError(f"Missing source file {relative_path}") from exc
    digest = hashlib.sha256(content).hexdigest()
    if digest != metadata.get("sha256"):
        raise HistoricalFixtureStatsError(
            f"SHA-256 mismatch for {relative_path}; reacquire the source snapshot"
        )
    return content, digest


def _read_verified_csv(
    snapshot_dir: Path,
    relative_path: str,
    metadata: dict[str, Any],
) -> tuple[list[str], list[dict[str, str]], str]:
    content, digest = _read_verified_file(snapshot_dir, relative_path, metadata)
    # Decode and parse from memory so the bytes verified above are exactly what is loaded.
    import io

    try:
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
        if not reader.fieldnames or any(not name.strip() for name in reader.fieldnames):
            raise HistoricalFixtureStatsError(f"CSV has an invalid header: {relative_path}")
        if len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise HistoricalFixtureStatsError(f"CSV has duplicate columns: {relative_path}")
        rows = list(reader)
        if any(None in row or any(value is None for value in row.values()) for row in rows):
            raise HistoricalFixtureStatsError(f"Malformed CSV row width: {relative_path}")
    except (UnicodeDecodeError, csv.Error) as exc:
        raise HistoricalFixtureStatsError(f"Malformed CSV {relative_path}") from exc
    return reader.fieldnames, rows, digest


def _team_key(season: str, source_team_id: int | None, normalized_name: str) -> str:
    if source_team_id is not None:
        return f"team:{season}:{source_team_id}"
    digest = hashlib.sha256(normalized_name.encode("utf-8")).hexdigest()[:16]
    return f"team:{season}:name:{digest}"


def _ensure_schema(path: str | Path) -> None:
    initialize_database(path)


def load_historical_player_fixture_stats(
    snapshot_dir: str | Path,
    *,
    season: str,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Load one immutable season snapshot into canonical player-fixture history.

    The exact commit-pinned directory containing manifest.json must be supplied.
    Re-running an identical snapshot is a no-op; conflicting records or duplicate
    player-fixture keys fail rather than being silently overwritten.
    """
    snapshot = Path(snapshot_dir)
    manifest, file_metadata = _manifest_files(snapshot, season)
    source_commit = manifest["source_commit"]
    gameweek_paths = sorted(
        path for path in file_metadata if _GAMEWEEK_FILE.fullmatch(path)
    )

    teams_by_id: dict[int, dict[str, Any]] = {}
    team_id_by_name: dict[str, int] = {}
    team_records: dict[str, dict[str, Any]] = {}
    if "teams.csv" in file_metadata:
        headers, rows, _ = _read_verified_csv(
            snapshot, "teams.csv", file_metadata["teams.csv"]
        )
        if not {"id", "name"} <= set(headers):
            raise HistoricalFixtureStatsError("teams.csv must contain id and name")
        for row in rows:
            team = normalize_team(row, season=season)
            normalized = team.normalized_name
            if team.source_team_id in teams_by_id or normalized in team_id_by_name:
                raise HistoricalFixtureStatsError("teams.csv contains duplicate team identities")
            teams_by_id[team.source_team_id] = {
                "key": team.season_team_key,
                "source_team_id": team.source_team_id,
                "name": team.source_team_name,
                "short_name": team.source_short_name,
                "normalized_name": normalized,
            }
            team_id_by_name[normalized] = team.source_team_id
            team_records[team.season_team_key] = teams_by_id[team.source_team_id]

    fixture_metadata: dict[int, dict[str, Any]] = {}
    if "fixtures.csv" in file_metadata:
        headers, rows, _ = _read_verified_csv(
            snapshot, "fixtures.csv", file_metadata["fixtures.csv"]
        )
        if not {"id", "event"} <= set(headers):
            raise HistoricalFixtureStatsError("fixtures.csv must contain id and event")
        for row in rows:
            fixture_id = _parse_int(row.get("id"), field="fixtures.id", required=True)
            if fixture_id in fixture_metadata:
                raise HistoricalFixtureStatsError(f"fixtures.csv repeats fixture id {fixture_id}")
            fixture_metadata[fixture_id] = {
                "source_gameweek_id": _parse_int(row.get("event"), field="fixtures.event"),
                "team_h": _parse_int(row.get("team_h"), field="fixtures.team_h"),
                "team_a": _parse_int(row.get("team_a"), field="fixtures.team_a"),
                "kickoff_time": row.get("kickoff_time") or None,
                "started": _parse_bool(row.get("started"), field="fixtures.started"),
                "finished": _parse_bool(row.get("finished"), field="fixtures.finished"),
                "team_h_score": _parse_int(row.get("team_h_score"), field="fixtures.team_h_score"),
                "team_a_score": _parse_int(row.get("team_a_score"), field="fixtures.team_a_score"),
                "source_record_json": json.dumps(row, sort_keys=True, separators=(",", ":")),
            }

    parsed_rows: list[dict[str, Any]] = []
    observed_sides: dict[int, dict[bool, set[tuple[str, int]]]] = defaultdict(
        lambda: {True: set(), False: set()}
    )
    for relative_path in gameweek_paths:
        headers, rows, digest = _read_verified_csv(
            snapshot, relative_path, file_metadata[relative_path]
        )
        if not _REQUIRED_GAMEWEEK_COLUMNS <= set(headers):
            missing = sorted(_REQUIRED_GAMEWEEK_COLUMNS - set(headers))
            raise HistoricalFixtureStatsError(
                f"{relative_path} is missing required columns: {', '.join(missing)}"
            )
        for row_number, row in enumerate(rows, start=2):
            player_id = _parse_int(row.get("element"), field="element", required=True)
            fixture_id = _parse_int(row.get("fixture"), field="fixture", required=True)
            _parse_int(row.get("total_points"), field="total_points", required=True)
            gameweek_match = _GAMEWEEK_FILE.fullmatch(relative_path)
            assert gameweek_match is not None
            file_gameweek_id = int(gameweek_match.group("gameweek"))
            row_gameweek_id = _parse_int(row.get("round"), field="round")
            fixture = fixture_metadata.get(fixture_id, {})
            fixture_gameweek_id = fixture.get("source_gameweek_id")

            # The file, row and fixture metadata describe the same actual FPL event.
            # Reject disagreements rather than silently assigning a postponed fixture
            # to whichever source happens to be read first.
            if row_gameweek_id is not None and row_gameweek_id != file_gameweek_id:
                raise HistoricalFixtureStatsError(
                    f"{relative_path}:{row_number} round {row_gameweek_id} does not "
                    f"match its file gameweek {file_gameweek_id}"
                )
            if fixture_gameweek_id is not None and fixture_gameweek_id != file_gameweek_id:
                raise HistoricalFixtureStatsError(
                    f"{relative_path}:{row_number} fixture {fixture_id} event "
                    f"{fixture_gameweek_id} does not match file gameweek {file_gameweek_id}"
                )
            if (
                fixture_gameweek_id is not None
                and row_gameweek_id is not None
                and fixture_gameweek_id != row_gameweek_id
            ):
                raise HistoricalFixtureStatsError(
                    f"{relative_path}:{row_number} fixture {fixture_id} event "
                    f"{fixture_gameweek_id} conflicts with row round {row_gameweek_id}"
                )
            gameweek_id = fixture_gameweek_id or row_gameweek_id or file_gameweek_id
            was_home = _parse_bool(row.get("was_home"), field="was_home")
            team_name = (row.get("team") or "").strip()
            opponent_id = _parse_int(row.get("opponent_team"), field="opponent_team")
            if team_name and was_home is not None and opponent_id is not None:
                observed_sides[fixture_id][was_home].add((team_name, opponent_id))
            parsed_rows.append(
                {
                    "row": row,
                    "row_number": row_number,
                    "source_file": relative_path,
                    "source_sha256": digest,
                    "source_player_id": player_id,
                    "source_fixture_id": fixture_id,
                    "source_gameweek_id": gameweek_id,
                    "source_team_name": team_name or None,
                    "source_opponent_team_id": opponent_id,
                    "was_home": was_home,
                }
            )

    # Older seasons lack teams.csv. Where both sides are represented, the opponent
    # ID from each side identifies the other side's ID; use this only as a local map.
    for sides in observed_sides.values():
        home_names = {name for name, _ in sides[True]}
        away_names = {name for name, _ in sides[False]}
        away_ids = {opponent for _, opponent in sides[True]}
        home_ids = {opponent for _, opponent in sides[False]}
        if len(home_names) == len(away_names) == len(away_ids) == len(home_ids) == 1:
            home_name = next(iter(home_names))
            away_name = next(iter(away_names))
            home_id = next(iter(home_ids))
            away_id = next(iter(away_ids))
            for name, team_id in ((home_name, home_id), (away_name, away_id)):
                normalized = normalize_name(name)
                if normalized is None:
                    continue
                existing = team_id_by_name.get(normalized)
                if existing is not None and existing != team_id:
                    raise HistoricalFixtureStatsError(
                        f"Team name {name!r} maps to conflicting source IDs"
                    )
                team_id_by_name[normalized] = team_id

    player_records: dict[str, HistoricalPlayer] = {}
    # Register every acquired gameweek, including header-only files for blank weeks.
    gameweek_records: dict[str, dict[str, Any]] = {}
    for relative_path in gameweek_paths:
        match = _GAMEWEEK_FILE.fullmatch(relative_path)
        assert match is not None
        file_gameweek_id = int(match.group("gameweek"))
        gameweek = normalize_gameweek(file_gameweek_id, season=season)
        gameweek_records[gameweek.season_gameweek_key] = {
            "season_gameweek_key": gameweek.season_gameweek_key,
            "season": season,
            "source_gameweek_id": file_gameweek_id,
            "source_label": gameweek.source_label,
        }
    stats_records: list[dict[str, Any]] = []
    seen_keys: dict[tuple[str, str], tuple[str, int]] = {}
    for item in parsed_rows:
        row = item["row"]
        player_id = item["source_player_id"]
        fixture_id = item["source_fixture_id"]
        gameweek_id = item["source_gameweek_id"]
        player = normalize_player(
            {"id": player_id, "web_name": row.get("name")},
            season=season,
        )
        player_records[player.season_player_key] = player
        gameweek = normalize_gameweek(gameweek_id, season=season)
        gameweek_records[gameweek.season_gameweek_key] = {
            "season_gameweek_key": gameweek.season_gameweek_key,
            "season": season,
            "source_gameweek_id": gameweek_id,
            "source_label": gameweek.source_label,
        }
        normalized_team_name = normalize_name(item["source_team_name"])
        source_team_id = (
            team_id_by_name.get(normalized_team_name)
            if normalized_team_name is not None
            else None
        )
        team_key = (
            _team_key(season, source_team_id, normalized_team_name)
            if normalized_team_name is not None
            else None
        )
        if team_key and team_key not in team_records:
            team_records[team_key] = {
                "key": team_key,
                "source_team_id": source_team_id,
                "name": item["source_team_name"],
                "short_name": None,
                "normalized_name": normalized_team_name,
            }
        fixture_key = f"fixture:{season}:{fixture_id}"
        player_fixture_key = (player.season_player_key, fixture_key)
        source_file = item["source_file"]
        source_row_number = item["row_number"]
        if player_fixture_key in seen_keys:
            previous_file, previous_row = seen_keys[player_fixture_key]
            raise DuplicateHistoricalFixtureError(
                f"Duplicate player-fixture record {player_fixture_key}: "
                f"{previous_file}:{previous_row} and {source_file}:{source_row_number}"
            )
        seen_keys[player_fixture_key] = (source_file, source_row_number)

        raw_record = json.dumps(row, sort_keys=True, separators=(",", ":"))
        converted: dict[str, Any] = {}
        for field in _STAT_COLUMNS:
            if field in _INT_FIELDS:
                converted[field] = _parse_int(row.get(field), field=field)
            elif field in _FLOAT_FIELDS:
                converted[field] = _parse_float(row.get(field), field=field)
        converted["was_home"] = item["was_home"]
        stats_records.append(
            {
                **item,
                "season_player_key": player.season_player_key,
                "season_team_key": team_key,
                "source_team_id": source_team_id,
                "season_gameweek_key": gameweek.season_gameweek_key,
                "season_fixture_key": fixture_key,
                "source_record_json": raw_record,
                "stats": converted,
            }
        )

    # Retain all fixture metadata, including postponed fixtures with no event yet.
    # A fixture receives its actual gameweek only when the source provides one.
    fixture_records: dict[str, dict[str, Any]] = {}
    for fixture_id, metadata in fixture_metadata.items():
        fixture_key = f"fixture:{season}:{fixture_id}"
        fixture_records[fixture_key] = {
            "season_fixture_key": fixture_key,
            "season": season,
            "source_fixture_id": fixture_id,
            "source_gameweek_id": metadata.get("source_gameweek_id"),
            "team_h": metadata.get("team_h"),
            "team_a": metadata.get("team_a"),
            "kickoff_time": metadata.get("kickoff_time"),
            "started": metadata.get("started"),
            "finished": metadata.get("finished"),
            "team_h_score": metadata.get("team_h_score"),
            "team_a_score": metadata.get("team_a_score"),
            "source_record_json": metadata.get("source_record_json"),
        }

    for item in stats_records:
        fixture_key = item["season_fixture_key"]
        fixture_id = item["source_fixture_id"]
        fixture_record = fixture_records.get(fixture_key)
        if fixture_record is None:
            fixture_record = {
                "season_fixture_key": fixture_key,
                "season": season,
                "source_fixture_id": fixture_id,
                "source_gameweek_id": item["source_gameweek_id"],
                "team_h": None,
                "team_a": None,
                "kickoff_time": None,
                "started": None,
                "finished": None,
                "team_h_score": None,
                "team_a_score": None,
                "source_record_json": None,
            }
            fixture_records[fixture_key] = fixture_record
        elif fixture_record["source_gameweek_id"] is None:
            fixture_record["source_gameweek_id"] = item["source_gameweek_id"]
        elif fixture_record["source_gameweek_id"] != item["source_gameweek_id"]:
            raise HistoricalFixtureStatsError(
                f"Fixture {fixture_key} appears in conflicting gameweeks"
            )

    # Store canonical entity and fact records atomically. Re-imports are idempotent,
    # while changed source rows for an existing key require a new explicit review.
    _ensure_schema(db_path)
    with connect_database(db_path) as connection:
        connection.execute("BEGIN TRANSACTION")
        try:
            for team in team_records.values():
                connection.execute(
                    """
                    INSERT INTO historical_teams
                    (season_team_key, season, source_team_id, source_team_name,
                     source_short_name, normalized_name)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT DO NOTHING
                    """,
                    [
                        team["key"],
                        season,
                        team["source_team_id"],
                        team["name"],
                        team["short_name"],
                        team["normalized_name"],
                    ],
                )
            for player in player_records.values():
                connection.execute(
                    """
                    INSERT INTO historical_players
                    (season_player_key, season, source_player_id, source_first_name,
                     source_second_name, source_web_name, normalized_name, season_team_key)
                    VALUES (?, ?, ?, ?, ?, ?, ?, NULL)
                    ON CONFLICT DO NOTHING
                    """,
                    [
                        player.season_player_key,
                        season,
                        player.source_player_id,
                        player.source_first_name,
                        player.source_second_name,
                        player.source_web_name,
                        player.normalized_name,
                    ],
                )
            for gameweek in gameweek_records.values():
                connection.execute(
                    """
                    INSERT INTO historical_gameweeks
                    (season_gameweek_key, season, source_gameweek_id, source_label)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT DO NOTHING
                    """,
                    [
                        gameweek["season_gameweek_key"],
                        gameweek["season"],
                        gameweek["source_gameweek_id"],
                        gameweek["source_label"],
                    ],
                )
            for fixture in fixture_records.values():
                connection.execute(
                    """
                    INSERT INTO historical_fixtures
                    (season_fixture_key, season, source_fixture_id, source_gameweek_id,
                     team_h, team_a, kickoff_time, started, finished, team_h_score,
                     team_a_score, source_record_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?::JSON)
                    ON CONFLICT DO NOTHING
                    """,
                    [
                        fixture["season_fixture_key"],
                        fixture["season"],
                        fixture["source_fixture_id"],
                        fixture["source_gameweek_id"],
                        fixture["team_h"],
                        fixture["team_a"],
                        fixture["kickoff_time"],
                        fixture["started"],
                        fixture["finished"],
                        fixture["team_h_score"],
                        fixture["team_a_score"],
                        fixture["source_record_json"],
                    ],
                )
            for item in stats_records:
                columns = [
                    "season_player_key",
                    "season_fixture_key",
                    "season",
                    "source_player_id",
                    "source_fixture_id",
                    "season_team_key",
                    "source_team_id",
                    "source_team_name",
                    "season_gameweek_key",
                    "source_gameweek_id",
                    "source_opponent_team_id",
                    *_STAT_COLUMNS,
                    "was_home",
                    "source_file",
                    "source_row_number",
                    "source_commit",
                    "source_sha256",
                    "source_record_json",
                ]
                values = [
                    item["season_player_key"],
                    item["season_fixture_key"],
                    season,
                    item["source_player_id"],
                    item["source_fixture_id"],
                    item["season_team_key"],
                    item["source_team_id"],
                    item["source_team_name"],
                    item["season_gameweek_key"],
                    item["source_gameweek_id"],
                    item["source_opponent_team_id"],
                    *(item["stats"].get(field) for field in _STAT_COLUMNS),
                    item["was_home"],
                    item["source_file"],
                    item["row_number"],
                    source_commit,
                    item["source_sha256"],
                    item["source_record_json"],
                ]
                existing = connection.execute(
                    """
                    SELECT CAST(source_record_json AS VARCHAR), source_sha256
                    FROM historical_player_fixture_stats
                    WHERE season_player_key = ? AND season_fixture_key = ?
                    """,
                    [item["season_player_key"], item["season_fixture_key"]],
                ).fetchone()
                if existing:
                    if existing[0] != item["source_record_json"] or existing[1] != item["source_sha256"]:
                        raise HistoricalFixtureStatsError(
                            f"Existing player-fixture record differs for "
                            f"{item['season_player_key']} / {item['season_fixture_key']}"
                        )
                    continue
                placeholders = ", ".join(["?"] * (len(values) - 1) + ["?::JSON"])
                column_sql = ", ".join(columns)
                connection.execute(
                    f"INSERT INTO historical_player_fixture_stats ({column_sql}) "
                    f"VALUES ({placeholders})",
                    values,
                )
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise

    return {
        "season": season,
        "source_commit": source_commit,
        "players": len(player_records),
        "teams": len(team_records),
        "fixtures": len(fixture_records),
        "records": len(stats_records),
        "raw_files": len(gameweek_paths),
        "database": str(db_path),
    }
