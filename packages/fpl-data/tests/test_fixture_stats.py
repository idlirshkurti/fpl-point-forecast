"""Tests for fixture-grain historical FPL statistics loading."""

from __future__ import annotations

import hashlib
import json

import pytest

from fpl_data.db import connect_database
from fpl_data.ingestion.fixture_stats import (
    DuplicateHistoricalFixtureError,
    HistoricalFixtureStatsError,
    load_historical_player_fixture_stats,
)


def write_snapshot(
    root,
    *,
    gameweek_files: dict[str, str] | None = None,
    include_teams: bool = True,
    include_fixtures: bool = True,
    fixtures_content: str | None = None,
):
    files = {
        "gws/gw1.csv": (
            "element,fixture,round,name,team,opponent_team,was_home,total_points,"
            "minutes,goals_scored,assists,expected_goals,xP,saves\n"
            "10,100,1,Player One,Alpha FC,2,True,0,0,0,0,,0.0,\n"
            "10,101,1,Player One,Alpha FC,3,False,7,90,1,0,0.45,4.1,\n"
            "11,100,1,Player Two,Beta FC,1,False,3,90,0,1,0.12,2.2,0\n"
        ),
        **(gameweek_files or {}),
    }
    if include_teams:
        files["teams.csv"] = (
            "id,name,short_name\n1,Alpha FC,ALP\n2,Beta FC,BET\n3,Gamma FC,GAM\n"
        )
    if include_fixtures:
        files["fixtures.csv"] = fixtures_content or (
            "id,event,team_h,team_a,kickoff_time,started,finished,team_h_score,team_a_score\n"
            "100,1,1,2,2023-08-12T14:00:00Z,True,True,1,0\n"
            "101,1,3,1,2023-08-13T16:30:00Z,True,True,0,2\n"
        )
    entries = []
    for relative_path, text in files.items():
        path = root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        content = text.encode("utf-8")
        path.write_bytes(content)
        entries.append(
            {
                "path": relative_path,
                "source_url": f"https://example.test/{relative_path}",
                "sha256": hashlib.sha256(content).hexdigest(),
                "size_bytes": len(content),
            }
        )
    (root / "manifest.json").write_text(
        json.dumps(
            {
                "source_repository": "vaastav/Fantasy-Premier-League",
                "source_commit": "a" * 40,
                "season": "2023-24",
                "files": entries,
            }
        ),
        encoding="utf-8",
    )
    return root


def test_loads_fixture_grain_stats_and_populates_dimension_tables(tmp_path) -> None:
    snapshot = write_snapshot(tmp_path / "snapshot")
    db_path = tmp_path / "fpl.duckdb"

    result = load_historical_player_fixture_stats(
        snapshot,
        season="2023-24",
        db_path=db_path,
    )

    assert result["records"] == 3
    assert result["players"] == 2
    assert result["teams"] == 3
    assert result["fixtures"] == 2

    with connect_database(db_path) as connection:
        rows = connection.execute(
            """
            SELECT season_player_key, season_fixture_key, season_team_key,
                   season_gameweek_key, total_points, minutes, goals_scored,
                   expected_goals, xP, was_home, source_file, source_row_number,
                   source_commit, source_sha256, CAST(source_record_json AS VARCHAR)
            FROM historical_player_fixture_stats
            ORDER BY source_player_id, source_fixture_id
            """
        ).fetchall()
        assert connection.execute("SELECT COUNT(*) FROM historical_players").fetchone()[0] == 2
        assert connection.execute("SELECT COUNT(*) FROM historical_teams").fetchone()[0] == 3
        assert connection.execute("SELECT COUNT(*) FROM historical_gameweeks").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM historical_fixtures").fetchone()[0] == 2

    assert len(rows) == 3
    first_player_rows = [row for row in rows if row[0] == "player:2023-24:10"]
    assert len(first_player_rows) == 2  # Double gameweek remains two fixture rows.
    assert first_player_rows[0][1] == "fixture:2023-24:100"
    assert first_player_rows[1][1] == "fixture:2023-24:101"
    assert first_player_rows[0][2] == "team:2023-24:1"
    assert first_player_rows[0][3] == "gameweek:2023-24:1"
    assert first_player_rows[0][4] == 0  # A real zero is not converted to NULL.
    assert first_player_rows[0][5] == 0
    assert first_player_rows[0][7] is None  # An empty expected-goals cell stays NULL.
    assert first_player_rows[0][8] == 0.0
    assert first_player_rows[0][9] is True
    assert first_player_rows[0][10] == "gws/gw1.csv"
    assert first_player_rows[0][11] == 2
    assert first_player_rows[0][12] == "a" * 40
    assert len(first_player_rows[0][13]) == 64
    assert '"total_points":"0"' in first_player_rows[0][14]


def test_reimporting_identical_snapshot_is_idempotent(tmp_path) -> None:
    snapshot = write_snapshot(tmp_path / "snapshot")
    db_path = tmp_path / "fpl.duckdb"

    first = load_historical_player_fixture_stats(snapshot, season="2023-24", db_path=db_path)
    second = load_historical_player_fixture_stats(snapshot, season="2023-24", db_path=db_path)

    assert first["records"] == second["records"] == 3
    with connect_database(db_path) as connection:
        assert (
            connection.execute("SELECT COUNT(*) FROM historical_player_fixture_stats").fetchone()[0]
            == 3
        )


def test_duplicate_player_fixture_rows_across_same_gameweek_files_are_rejected(tmp_path) -> None:
    duplicate_file = (
        "element,fixture,round,name,team,opponent_team,was_home,total_points\n"
        "10,100,1,Player One,Alpha FC,2,True,0\n"
    )
    snapshot = write_snapshot(
        tmp_path / "snapshot",
        gameweek_files={"gws/gw01.csv": duplicate_file},
    )

    with pytest.raises(DuplicateHistoricalFixtureError, match="Duplicate player-fixture"):
        load_historical_player_fixture_stats(
            snapshot,
            season="2023-24",
            db_path=tmp_path / "fpl.duckdb",
        )


def test_manifest_hash_mismatch_is_rejected(tmp_path) -> None:
    snapshot = write_snapshot(tmp_path / "snapshot")
    gameweek = snapshot / "gws/gw1.csv"
    gameweek.write_text(gameweek.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    with pytest.raises(HistoricalFixtureStatsError, match="SHA-256 mismatch"):
        load_historical_player_fixture_stats(
            snapshot,
            season="2023-24",
            db_path=tmp_path / "fpl.duckdb",
        )


def test_gameweek_can_be_resolved_from_fixture_when_round_is_blank(tmp_path) -> None:
    csv_content = (
        "element,fixture,round,name,team,opponent_team,was_home,total_points\n"
        "10,100,,Player One,Alpha FC,2,True,2\n"
    )
    snapshot = write_snapshot(
        tmp_path / "snapshot",
        gameweek_files={"gws/gw1.csv": csv_content},
    )

    result = load_historical_player_fixture_stats(
        snapshot,
        season="2023-24",
        db_path=tmp_path / "fpl.duckdb",
    )

    assert result["records"] == 1
    with connect_database(tmp_path / "fpl.duckdb") as connection:
        row = connection.execute(
            "SELECT season_gameweek_key, source_gameweek_id "
            "FROM historical_player_fixture_stats"
        ).fetchone()
    assert row == ("gameweek:2023-24:1", 1)


def test_old_season_without_team_reference_uses_season_scoped_name_key(tmp_path) -> None:
    csv_content = (
        "element,fixture,round,name,team,opponent_team,was_home,total_points\n"
        "10,100,1,Player One,Old Town FC,2,True,2\n"
    )
    snapshot = write_snapshot(
        tmp_path / "snapshot",
        gameweek_files={"gws/gw1.csv": csv_content},
        include_teams=False,
        include_fixtures=False,
    )

    load_historical_player_fixture_stats(
        snapshot,
        season="2023-24",
        db_path=tmp_path / "fpl.duckdb",
    )
    with connect_database(tmp_path / "fpl.duckdb") as connection:
        row = connection.execute(
            "SELECT season_team_key, source_team_id, source_team_name "
            "FROM historical_player_fixture_stats"
        ).fetchone()
    assert row[0].startswith("team:2023-24:name:")
    assert row[1] is None
    assert row[2] == "Old Town FC"


def test_required_points_and_fixture_ids_are_validated(tmp_path) -> None:
    invalid = (
        "element,fixture,round,name,total_points\n"
        "10,,1,Player One,2\n"
    )
    snapshot = write_snapshot(
        tmp_path / "snapshot",
        gameweek_files={"gws/gw1.csv": invalid},
    )

    with pytest.raises(HistoricalFixtureStatsError, match="fixture"):
        load_historical_player_fixture_stats(
            snapshot,
            season="2023-24",
            db_path=tmp_path / "fpl.duckdb",
        )


def test_snapshot_season_must_match_requested_season(tmp_path) -> None:
    snapshot = write_snapshot(tmp_path / "snapshot")
    with pytest.raises(HistoricalFixtureStatsError, match="does not match"):
        load_historical_player_fixture_stats(
            snapshot,
            season="2022-23",
            db_path=tmp_path / "fpl.duckdb",
        )



def test_player_gameweek_view_aggregates_double_gameweek_without_losing_fixture_grain(
    tmp_path,
) -> None:
    snapshot = write_snapshot(tmp_path / "snapshot")
    db_path = tmp_path / "fpl.duckdb"

    load_historical_player_fixture_stats(snapshot, season="2023-24", db_path=db_path)

    with connect_database(db_path) as connection:
        aggregate = connection.execute(
            """
            SELECT fixture_count, total_points, minutes, goals_scored, expected_goals
            FROM historical_player_gameweek_stats
            WHERE season_player_key = 'player:2023-24:10'
              AND source_gameweek_id = 1
            """
        ).fetchone()
        fixture_count = connection.execute(
            """
            SELECT COUNT(*) FROM historical_player_fixture_stats
            WHERE season_player_key = 'player:2023-24:10'
              AND source_gameweek_id = 1
            """
        ).fetchone()[0]

    assert aggregate == (2, 7, 90, 1, pytest.approx(0.45))
    assert fixture_count == 2


def test_blank_gameweek_and_postponed_fixture_are_preserved_without_synthetic_facts(
    tmp_path,
) -> None:
    header = "element,fixture,round,name,team,opponent_team,was_home,total_points\n"
    snapshot = write_snapshot(
        tmp_path / "snapshot",
        gameweek_files={
            "gws/gw1.csv": header + "10,100,1,Player One,Alpha FC,2,True,2\n",
            "gws/gw2.csv": header,
            "gws/gw3.csv": header + "10,101,3,Player One,Alpha FC,3,True,5\n",
        },
        fixtures_content=(
            "id,event,team_h,team_a,kickoff_time,started,finished,team_h_score,team_a_score\n"
            "100,1,1,2,2023-08-12T14:00:00Z,True,True,1,0\n"
            "101,3,3,1,2023-08-13T16:30:00Z,True,True,0,2\n"
            "102,,,,,,,,\n"
        ),
    )
    db_path = tmp_path / "fpl.duckdb"

    load_historical_player_fixture_stats(snapshot, season="2023-24", db_path=db_path)

    with connect_database(db_path) as connection:
        gameweeks = connection.execute(
            "SELECT source_gameweek_id FROM historical_gameweeks ORDER BY source_gameweek_id"
        ).fetchall()
        fixtures = connection.execute(
            """
            SELECT source_fixture_id, source_gameweek_id
            FROM historical_fixtures
            ORDER BY source_fixture_id
            """
        ).fetchall()
        facts = connection.execute(
            """
            SELECT source_fixture_id, source_gameweek_id
            FROM historical_player_fixture_stats
            ORDER BY source_fixture_id
            """
        ).fetchall()
        blank_week_rows = connection.execute(
            """
            SELECT COUNT(*) FROM historical_player_gameweek_stats
            WHERE source_gameweek_id = 2
            """
        ).fetchone()[0]

    assert gameweeks == [(1,), (2,), (3,)]
    assert fixtures == [(100, 1), (101, 3), (102, None)]
    assert facts == [(100, 1), (101, 3)]
    assert blank_week_rows == 0


def test_fixture_event_and_row_round_disagreement_fails_explicitly(tmp_path) -> None:
    snapshot = write_snapshot(
        tmp_path / "snapshot",
        fixtures_content=(
            "id,event,team_h,team_a,kickoff_time,started,finished,team_h_score,team_a_score\n"
            "100,2,1,2,2023-08-12T14:00:00Z,True,True,1,0\n"
            "101,1,3,1,2023-08-13T16:30:00Z,True,True,0,2\n"
        ),
    )

    with pytest.raises(HistoricalFixtureStatsError, match="does not match file gameweek"):
        load_historical_player_fixture_stats(
            snapshot,
            season="2023-24",
            db_path=tmp_path / "fpl.duckdb",
        )


def test_historical_quality_report_passes_and_reports_optional_missingness(tmp_path) -> None:
    from fpl_data.quality import validate_historical_dataset

    snapshot = write_snapshot(tmp_path / "snapshot")
    db_path = tmp_path / "fpl.duckdb"
    load_historical_player_fixture_stats(snapshot, season="2023-24", db_path=db_path)

    report = validate_historical_dataset(snapshot, season="2023-24", db_path=db_path)

    assert report["status"] == "passed"
    assert report["errors"] == []
    assert report["source_rows"] == report["imported_rows"] == 3
    assert report["source_files"] == {"gws/gw1.csv": 3}
    assert report["missingness"]["expected_goals"]["missing"] == 1


def test_historical_quality_report_fails_for_orphans_and_row_count_mismatch(tmp_path) -> None:
    from fpl_data.quality import validate_historical_dataset

    snapshot = write_snapshot(tmp_path / "snapshot")
    db_path = tmp_path / "fpl.duckdb"
    load_historical_player_fixture_stats(snapshot, season="2023-24", db_path=db_path)
    with connect_database(db_path) as connection:
        connection.execute(
            "UPDATE historical_player_fixture_stats "
            "SET season_gameweek_key = 'gameweek:2023-24:99' "
            "WHERE source_player_id = 10"
        )
        connection.execute(
            "DELETE FROM historical_player_fixture_stats WHERE source_player_id = 11"
        )

    report = validate_historical_dataset(snapshot, season="2023-24", db_path=db_path)
    codes = {item["code"] for item in report["errors"]}

    assert report["status"] == "failed"
    assert "orphan_gameweek" in codes
    assert "row_count_mismatch" in codes
