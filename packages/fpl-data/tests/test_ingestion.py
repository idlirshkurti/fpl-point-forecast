from fpl_data.db import connect_database
from fpl_data.ingestion.pipeline import ingest_current_data


class FakeFPLClient:
    def bootstrap(self):
        return {
            "teams": [{"id": 1, "name": "Arsenal", "short_name": "ARS", "strength": 4}],
            "events": [
                {
                    "id": 1,
                    "name": "Gameweek 1",
                    "deadline_time": "2026-08-14T17:30:00Z",
                    "finished": False,
                    "is_current": False,
                    "is_next": True,
                }
            ],
            "elements": [
                {
                    "id": 10,
                    "first_name": "Test",
                    "second_name": "Player",
                    "web_name": "Player",
                    "team": 1,
                    "element_type": 3,
                    "now_cost": 75,
                    "status": "a",
                    "chance_of_playing_next_round": 100,
                    "minutes": 0,
                    "total_points": 0,
                }
            ],
        }

    def fixtures(self):
        return [
            {
                "id": 100,
                "event": 1,
                "team_h": 1,
                "team_a": 2,
                "kickoff_time": "2026-08-15T14:00:00Z",
                "finished": False,
                "team_h_score": None,
                "team_a_score": None,
                "team_h_difficulty": 2,
                "team_a_difficulty": 4,
            }
        ]


def test_ingestion_persists_dimensions_snapshots_and_audit(tmp_path):
    db_path = tmp_path / "fpl.duckdb"
    raw_dir = tmp_path / "raw"
    counts = ingest_current_data(db_path, raw_dir, FakeFPLClient())

    assert counts == {"players": 1, "teams": 1, "gameweeks": 1, "fixtures": 1}
    with connect_database(db_path) as connection:
        assert connection.execute("SELECT web_name FROM players").fetchone()[0] == "Player"
        assert connection.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM player_snapshots").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM ingestion_log").fetchone()[0] == 2
    assert len(list(raw_dir.rglob("*.json"))) == 2


def test_reingestion_upserts_dimensions_without_duplicates(tmp_path):
    db_path = tmp_path / "fpl.duckdb"
    raw_dir = tmp_path / "raw"
    fake = FakeFPLClient()
    ingest_current_data(db_path, raw_dir, fake)
    ingest_current_data(db_path, raw_dir, fake)

    with connect_database(db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM players").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM teams").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM gameweeks").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM ingestion_log").fetchone()[0] == 4
