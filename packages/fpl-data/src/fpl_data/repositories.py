"""Typed DuckDB repositories for the FPL dimensions and fixture-grain facts."""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any, TypeVar

from fpl_data.db import DEFAULT_DB_PATH, connect_database
from fpl_data.models import Fixture, Gameweek, Player, PlayerFixtureStat, Team

T = TypeVar("T")


def _records(connection: Any, query: str, params: Sequence[Any] | None, model: type[T]) -> list[T]:
    cursor = connection.execute(query, params or [])
    names = [column[0] for column in cursor.description]
    return [model(**dict(zip(names, row, strict=True))) for row in cursor.fetchall()]


class FPLRepository:
    """Read-only repository over the shared FPL DuckDB schema.

    Each method opens a short-lived connection. Pass the same configured database path
    to share data between the forecast and agent applications.
    """

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)

    def list_players(self, *, team_id: int | None = None) -> list[Player]:
        query = "SELECT * FROM players"
        params: list[Any] = []
        if team_id is not None:
            query += " WHERE team_id = ?"
            params.append(team_id)
        query += " ORDER BY player_id"
        with connect_database(self.db_path) as connection:
            return _records(connection, query, params, Player)

    def get_player(self, player_id: int) -> Player | None:
        with connect_database(self.db_path) as connection:
            rows = _records(
                connection, "SELECT * FROM players WHERE player_id = ?", [player_id], Player
            )
        return rows[0] if rows else None

    def list_teams(self) -> list[Team]:
        with connect_database(self.db_path) as connection:
            return _records(connection, "SELECT * FROM teams ORDER BY team_id", None, Team)

    def list_gameweeks(self) -> list[Gameweek]:
        with connect_database(self.db_path) as connection:
            return _records(
                connection, "SELECT * FROM gameweeks ORDER BY gameweek_id", None, Gameweek
            )

    def list_fixtures(self, *, gameweek_id: int | None = None) -> list[Fixture]:
        query = "SELECT * FROM fixtures"
        params: list[Any] = []
        if gameweek_id is not None:
            query += " WHERE gameweek_id = ?"
            params.append(gameweek_id)
        query += " ORDER BY kickoff_time, fixture_id"
        with connect_database(self.db_path) as connection:
            return _records(connection, query, params, Fixture)

    def list_player_fixture_stats(
        self,
        *,
        player_id: int | None = None,
        gameweek_id: int | None = None,
        season: str | None = None,
    ) -> list[PlayerFixtureStat]:
        filters: list[str] = []
        params: list[Any] = []
        for column, value in (
            ("player_id", player_id),
            ("gameweek_id", gameweek_id),
            ("season", season),
        ):
            if value is not None:
                filters.append(f"{column} = ?")
                params.append(value)
        query = "SELECT * FROM player_gameweek_stats"
        if filters:
            query += " WHERE " + " AND ".join(filters)
        query += " ORDER BY season, gameweek_id, fixture_id, player_id"
        with connect_database(self.db_path) as connection:
            return _records(connection, query, params, PlayerFixtureStat)
