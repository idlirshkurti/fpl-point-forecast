"""Stable application-facing service for shared FPL data access."""
from __future__ import annotations

from pathlib import Path

from fpl_data.db import DEFAULT_DB_PATH
from fpl_data.models import Fixture, Gameweek, Player, PlayerFixtureStat, Team
from fpl_data.repositories import FPLRepository


class FPLDataService:
    """Typed service facade consumed by the forecast and agent applications."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.repository = FPLRepository(db_path)

    def players(self, *, team_id: int | None = None) -> list[Player]:
        return self.repository.list_players(team_id=team_id)

    def player(self, player_id: int) -> Player | None:
        return self.repository.get_player(player_id)

    def teams(self) -> list[Team]:
        return self.repository.list_teams()

    def gameweeks(self) -> list[Gameweek]:
        return self.repository.list_gameweeks()

    def fixtures(self, *, gameweek_id: int | None = None) -> list[Fixture]:
        return self.repository.list_fixtures(gameweek_id=gameweek_id)

    def player_fixture_stats(
        self,
        *,
        player_id: int | None = None,
        gameweek_id: int | None = None,
        season: str | None = None,
    ) -> list[PlayerFixtureStat]:
        return self.repository.list_player_fixture_stats(
            player_id=player_id, gameweek_id=gameweek_id, season=season
        )
