"""Tests for point-in-time historical training dataset construction."""
from __future__ import annotations

import hashlib
import json

from fpl_data.db import connect_database
from fpl_data.ingestion.fixture_stats import load_historical_player_fixture_stats
from fpl_forecast_app.dataset import (
    _completed_gameweeks,
    build_historical_training_dataset,
)


def _write_snapshot(root):
    header = (
        "element,fixture,round,name,team,opponent_team,was_home,total_points,"
        "minutes,goals_scored,assists,clean_sheets,bonus,expected_goals,expected_assists\n"
    )
    files = {
        "teams.csv": "id,name,short_name\n1,Alpha FC,ALP\n2,Beta FC,BET\n3,Gamma FC,GAM\n",
        "fixtures.csv": (
            "id,event,team_h,team_a,kickoff_time,started,finished,team_h_score,team_a_score\n"
            "100,1,1,2,2023-08-12T12:00:00Z,True,True,1,0\n"
            "101,1,3,1,2023-08-20T12:00:00Z,True,True,0,1\n"
            "200,2,1,2,2023-08-19T12:00:00Z,True,True,2,1\n"
            "300,3,1,2,2023-08-26T12:00:00Z,True,True,1,0\n"
            "301,3,1,3,2023-08-27T12:00:00Z,True,True,0,0\n"
            "400,4,1,2,2023-09-02T12:00:00Z,True,True,1,1\n"
        ),
        "gws/gw1.csv": header
        + "10,100,1,Player One,Alpha FC,2,True,5,90,1,0,0,1,0.3,0.1\n"
        + "10,101,1,Player One,Alpha FC,3,True,20,90,1,0,0,1,0.9,0.4\n"
        + "11,100,1,Player Two,Beta FC,1,False,2,60,0,0,0,0,0.0,0.0\n",
        "gws/gw2.csv": header
        + "10,200,2,Player One,Alpha FC,2,True,4,90,0,1,0,1,0.2,0.2\n"
        + "11,200,2,Player Two,Beta FC,1,False,1,30,0,0,0,0,0.0,0.0\n"
        + "12,200,2,Player Three,Alpha FC,2,True,6,90,1,0,0,1,0.4,0.0\n",
        "gws/gw3.csv": header
        + "10,300,3,Player One,Alpha FC,2,True,7,90,1,0,0,1,0.5,0.1\n"
        + "10,301,3,Player One,Alpha FC,3,True,8,90,0,1,0,1,0.3,0.3\n"
        + "12,300,3,Player Three,Alpha FC,2,True,3,45,0,0,0,0,0.1,0.0\n",
        "gws/gw4.csv": header
        + "10,400,4,Player One,Alpha FC,2,True,2,90,0,0,1,0,0.0,0.0\n",
    }
    manifest_files = []
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = content.encode()
        path.write_bytes(payload)
        manifest_files.append(
            {
                "path": relative,
                "source_url": f"https://example.test/{relative}",
                "sha256": hashlib.sha256(payload).hexdigest(),
                "size_bytes": len(payload),
            }
        )
    (root / "manifest.json").write_text(
        json.dumps(
            {
                "source_repository": "vaastav/Fantasy-Premier-League",
                "source_commit": "a" * 40,
                "season": "2023-24",
                "files": manifest_files,
            }
        ),
        encoding="utf-8",
    )
    return root


def test_builds_leakage_safe_rows_and_chronological_splits(tmp_path) -> None:
    snapshot = _write_snapshot(tmp_path / "snapshot")
    db_path = tmp_path / "fpl.duckdb"
    load_historical_player_fixture_stats(snapshot, season="2023-24", db_path=db_path)

    report = build_historical_training_dataset(db_path)

    assert report["rows"] > 0
    assert report["rows_by_split"] == {"train": 2, "validation": 3, "test": 3}
    with connect_database(db_path) as connection:
        rows = connection.execute(
            """
            SELECT prediction_gameweek_id, source_player_id, prediction_cutoff_at,
                   cutoff_is_estimated, last_gw_points, target_points,
                   target_fixture_count, split
            FROM historical_training_dataset
            ORDER BY prediction_gameweek_id, source_player_id
            """
        ).fetchall()

    gw2_player_one = next(row for row in rows if row[0] == 2 and row[1] == 10)
    # The postponed GW1 fixture took place after the GW2 cutoff and is excluded.
    assert gw2_player_one[4] == 5
    assert gw2_player_one[2].isoformat().startswith("2023-08-19T10:30:00")
    assert gw2_player_one[3] is True

    gw3_player_one = next(row for row in rows if row[0] == 3 and row[1] == 10)
    assert gw3_player_one[5] == 15
    assert gw3_player_one[6] == 2

    gw3_player_two = next(row for row in rows if row[0] == 3 and row[1] == 11)
    assert gw3_player_two[5] == 0
    assert gw3_player_two[6] == 0

    # A player first observed in GW2 is not included in that GW's pre-deadline roster.
    assert not any(row[0] == 2 and row[1] == 12 for row in rows)

    by_gameweek = {}
    for row in rows:
        by_gameweek.setdefault(row[0], row[7])
        assert by_gameweek[row[0]] == row[7]
    assert by_gameweek[2] == "train"
    assert by_gameweek[3] == "validation"
    assert by_gameweek[4] == "test"


def test_rebuild_is_idempotent(tmp_path) -> None:
    snapshot = _write_snapshot(tmp_path / "snapshot")
    db_path = tmp_path / "fpl.duckdb"
    load_historical_player_fixture_stats(snapshot, season="2023-24", db_path=db_path)

    first = build_historical_training_dataset(db_path)
    second = build_historical_training_dataset(db_path)

    assert first["rows"] == second["rows"]
    with connect_database(db_path) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM historical_training_dataset"
        ).fetchone()[0]
    assert count == first["rows"]


def test_gameweek_with_missing_fixture_kickoff_is_not_treated_as_complete() -> None:
    from datetime import datetime

    fixtures = [
        {
            "gameweek_id": 1,
            "kickoff_time": datetime(2023, 8, 12, 12, 0),
            "finished": True,
        },
        {"gameweek_id": 1, "kickoff_time": None, "finished": True},
    ]

    assert _completed_gameweeks(fixtures) == {}
