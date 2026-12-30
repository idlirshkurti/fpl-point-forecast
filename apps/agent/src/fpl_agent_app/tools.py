"""Typed, backend-neutral FPL tools exposed to the LangGraph agent."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from langchain_core.tools import tool

from fpl_agent_app.config import AgentConfig


DEMO_OVERVIEW = {
    "source": "deterministic demo fixture (not live FPL data)",
    "players": 3,
    "teams": 2,
    "gameweeks": 2,
    "sample_players": ["Demo Forward", "Demo Midfielder", "Demo Goalkeeper"],
}


def _json(value: Any) -> str:
    """Serialize service records without losing nulls or datetime information."""
    return json.dumps(value, default=_json_default, sort_keys=True)


def _json_default(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _player_name(player: Any) -> str:
    return player.web_name or " ".join(
        part for part in (player.first_name, player.second_name) if part
    )


def _sum_known(values: list[int | float | None]) -> int | float | None:
    known = [value for value in values if value is not None]
    return sum(known) if known else None


def _recent_gameweek_rows(stats: list[Any], last_n_gameweeks: int) -> list[dict[str, Any]]:
    """Aggregate fixture rows into gameweek rows, including double gameweeks."""
    grouped: dict[tuple[str, int], list[Any]] = defaultdict(list)
    for row in stats:
        if row.gameweek_id is not None:
            grouped[(row.season, row.gameweek_id)].append(row)

    result: list[dict[str, Any]] = []
    for (season, gameweek_id), rows in grouped.items():
        result.append(
            {
                "season": season,
                "gameweek_id": gameweek_id,
                "fixture_count": len(rows),
                "points": _sum_known([row.total_points for row in rows]),
                "minutes": _sum_known([row.minutes for row in rows]),
                "goals": _sum_known([row.goals_scored for row in rows]),
                "assists": _sum_known([row.assists for row in rows]),
                "clean_sheets": _sum_known([row.clean_sheets for row in rows]),
                "bonus": _sum_known([row.bonus for row in rows]),
            }
        )

    result.sort(key=lambda row: (row["season"], row["gameweek_id"]))
    return result[-last_n_gameweeks:]


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def build_tools(config: AgentConfig) -> list[Any]:
    """Build tools that call the shared FPLDataService, never database-specific SQL."""
    if config.demo:
        @tool
        def fpl_data_overview() -> str:
            """Summarize the deterministic demo dataset; this is not live FPL data."""
            return _json(DEMO_OVERVIEW)

        return [fpl_data_overview]

    from fpl_data import FPLDataService

    service = FPLDataService(config.db_path)

    @tool
    def fpl_data_overview() -> str:
        """Summarize the number of players, teams, and gameweeks in the configured FPL dataset."""
        return _json(
            {
                "source": "configured FPL data service",
                "players": len(service.players()),
                "teams": len(service.teams()),
                "gameweeks": len(service.gameweeks()),
            }
        )

    @tool
    def fpl_list_players(team_id: int | None = None, limit: int = 50) -> str:
        """List players, optionally filtered by FPL team ID. Limit must be between 1 and 100."""
        if team_id is not None and team_id <= 0:
            raise ValueError("team_id must be positive")
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        players = service.players(team_id=team_id)[:limit]
        return _json(
            {
                "count": len(players),
                "players": [
                    {
                        "player_id": player.player_id,
                        "name": _player_name(player),
                        "team_id": player.team_id,
                        "position_id": player.position_id,
                        "now_cost": player.now_cost,
                        "status": player.status,
                        "chance_of_playing_next_round": player.chance_of_playing_next_round,
                        "total_points": player.total_points,
                        "minutes": player.minutes,
                        "updated_at": player.updated_at,
                    }
                    for player in players
                ],
            }
        )

    @tool
    def fpl_get_player(player_id: int) -> str:
        """Get the current FPL profile and availability fields for one player ID."""
        if player_id <= 0:
            raise ValueError("player_id must be positive")
        player = service.player(player_id)
        if player is None:
            return _json({"error": "player_not_found", "player_id": player_id})
        return _json(
            {
                "player_id": player.player_id,
                "name": _player_name(player),
                "first_name": player.first_name,
                "second_name": player.second_name,
                "web_name": player.web_name,
                "team_id": player.team_id,
                "position_id": player.position_id,
                "now_cost": player.now_cost,
                "status": player.status,
                "chance_of_playing_next_round": player.chance_of_playing_next_round,
                "minutes": player.minutes,
                "total_points": player.total_points,
                "updated_at": player.updated_at,
            }
        )

    @tool
    def fpl_get_player_recent_stats(player_id: int, last_n_gameweeks: int = 5) -> str:
        """Get a player's recent gameweek statistics; double gameweeks are aggregated."""
        if player_id <= 0:
            raise ValueError("player_id must be positive")
        if not 1 <= last_n_gameweeks <= 10:
            raise ValueError("last_n_gameweeks must be between 1 and 10")
        player = service.player(player_id)
        if player is None:
            return _json({"error": "player_not_found", "player_id": player_id})
        rows = service.player_fixture_stats(player_id=player_id)
        gameweeks = _recent_gameweek_rows(rows, last_n_gameweeks)
        return _json(
            {
                "player_id": player_id,
                "player_name": _player_name(player),
                "gameweeks": gameweeks,
                "source": "shared FPL data service; fixture rows aggregated by season and gameweek",
            }
        )

    @tool
    def fpl_compare_players(player_ids: list[int], last_n_gameweeks: int = 5) -> str:
        """Compare 2–5 player IDs over the same number of recent observed gameweeks."""
        if not 2 <= len(player_ids) <= 5:
            raise ValueError("player_ids must contain between 2 and 5 IDs")
        if len(set(player_ids)) != len(player_ids) or any(value <= 0 for value in player_ids):
            raise ValueError("player_ids must be unique positive IDs")
        if not 1 <= last_n_gameweeks <= 10:
            raise ValueError("last_n_gameweeks must be between 1 and 10")

        comparisons: list[dict[str, Any]] = []
        for player_id in player_ids:
            player = service.player(player_id)
            if player is None:
                return _json({"error": "player_not_found", "player_id": player_id})
            gameweeks = _recent_gameweek_rows(
                service.player_fixture_stats(player_id=player_id), last_n_gameweeks
            )
            points = [row["points"] for row in gameweeks if row["points"] is not None]
            minutes = [row["minutes"] for row in gameweeks if row["minutes"] is not None]
            comparisons.append(
                {
                    "player_id": player_id,
                    "player_name": _player_name(player),
                    "gameweeks_included": len(gameweeks),
                    "points": sum(points) if points else None,
                    "average_points_per_observed_gameweek": (
                        round(sum(points) / len(points), 2) if points else None
                    ),
                    "minutes": sum(minutes) if minutes else None,
                    "gameweeks": gameweeks,
                }
            )
        return _json(
            {
                "last_n_gameweeks": last_n_gameweeks,
                "players": comparisons,
                "note": (
                    "Comparison uses each player's most recent observed gameweeks; "
                    "blank weeks without player-stat rows are not inferred."
                ),
            }
        )

    @tool
    def fpl_list_teams() -> str:
        """List FPL teams and their IDs, short names, and strength values."""
        return _json(
            [
                {
                    "team_id": team.team_id,
                    "name": team.team_name,
                    "short_name": team.short_name,
                    "strength": team.strength,
                }
                for team in service.teams()
            ]
        )

    @tool
    def fpl_get_upcoming_fixtures(gameweek_id: int | None = None, limit: int = 20) -> str:
        """List upcoming unfinished fixtures, optionally for one gameweek; limit is 1–100."""
        if gameweek_id is not None and gameweek_id <= 0:
            raise ValueError("gameweek_id must be positive")
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")

        now = datetime.now(UTC)
        teams = {team.team_id: team for team in service.teams()}
        fixtures = []
        for fixture in service.fixtures(gameweek_id=gameweek_id):
            if fixture.finished or fixture.kickoff_time is None:
                continue
            kickoff = _utc(fixture.kickoff_time)
            if kickoff < now:
                continue
            home = teams.get(fixture.team_h)
            away = teams.get(fixture.team_a)
            fixtures.append(
                {
                    "fixture_id": fixture.fixture_id,
                    "gameweek_id": fixture.gameweek_id,
                    "kickoff_time": kickoff,
                    "home_team": home.team_name if home else None,
                    "home_team_id": fixture.team_h,
                    "away_team": away.team_name if away else None,
                    "away_team_id": fixture.team_a,
                    "home_difficulty": fixture.team_h_difficulty,
                    "away_difficulty": fixture.team_a_difficulty,
                }
            )
        fixtures.sort(key=lambda item: (item["kickoff_time"], item["fixture_id"]))
        return _json(fixtures[:limit])

    return [
        fpl_data_overview,
        fpl_list_players,
        fpl_get_player,
        fpl_get_player_recent_stats,
        fpl_compare_players,
        fpl_list_teams,
        fpl_get_upcoming_fixtures,
    ]
