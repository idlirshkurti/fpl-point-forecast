from fpl_data.db import connect_database, initialize_database
from fpl_data.models import Player, PlayerFixtureStat
from fpl_data.repositories import FPLRepository
from fpl_data.service import FPLDataService


def test_typed_repositories_read_dimensions_and_fixture_grain(tmp_path):
    path = tmp_path / "fpl.duckdb"
    initialize_database(path)
    with connect_database(path) as connection:
        connection.execute(
            """INSERT INTO players
            (player_id, web_name, team_id, updated_at)
            VALUES (10, 'Saka', 1, TIMESTAMP '2026-08-01')"""
        )
        connection.execute(
            "INSERT INTO teams (team_id, team_name, short_name) VALUES (1, 'Arsenal', 'ARS')"
        )
        connection.execute(
            """INSERT INTO gameweeks (gameweek_id, name, is_next)
            VALUES (1, 'Gameweek 1', true)"""
        )
        connection.execute(
            """INSERT INTO fixtures (fixture_id, gameweek_id, team_h, team_a)
            VALUES (100, 1, 1, 2)"""
        )
        connection.execute(
            """INSERT INTO player_gameweek_stats
            (season, player_id, fixture_id, gameweek_id, total_points)
            VALUES ('2026-27', 10, 100, 1, 12)"""
        )

    repository = FPLRepository(path)
    player = repository.get_player(10)
    assert isinstance(player, Player)
    assert player.web_name == "Saka"
    assert repository.list_teams()[0].short_name == "ARS"
    assert repository.list_gameweeks()[0].is_next is True
    assert repository.list_fixtures(gameweek_id=1)[0].fixture_id == 100

    stats = repository.list_player_fixture_stats(player_id=10, season="2026-27")
    assert len(stats) == 1
    assert isinstance(stats[0], PlayerFixtureStat)
    assert stats[0].fixture_id == 100
    assert stats[0].total_points == 12


def test_service_facade_uses_configured_database(tmp_path):
    path = tmp_path / "fpl.duckdb"
    initialize_database(path)
    service = FPLDataService(path)
    assert service.players() == []
    assert service.teams() == []
