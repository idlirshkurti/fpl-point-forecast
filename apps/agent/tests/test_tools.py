"""Tests for typed agent tools backed by the shared FPL data service."""

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from fpl_agent_app.config import AgentConfig
from fpl_agent_app.tools import build_tools


def _player(player_id: int, name: str = "Test Player") -> SimpleNamespace:
    return SimpleNamespace(
        player_id=player_id,
        first_name="Test",
        second_name="Player",
        web_name=name,
        team_id=1,
        position_id=3,
        now_cost=75,
        status="a",
        chance_of_playing_next_round=None,
        minutes=900,
        total_points=80,
        updated_at=datetime(2026, 12, 1, tzinfo=UTC),
    )


def _stat(gameweek_id: int, fixture_id: int, points: int, minutes: int = 90) -> SimpleNamespace:
    return SimpleNamespace(
        season="2025-26",
        player_id=1,
        fixture_id=fixture_id,
        gameweek_id=gameweek_id,
        total_points=points,
        minutes=minutes,
        goals_scored=0,
        assists=0,
        clean_sheets=0,
        bonus=0,
    )


class FakeService:
    def __init__(self, _db_path: Path) -> None:
        self.rows = [_stat(1, 1, 2), _stat(2, 2, 5), _stat(2, 3, 3), _stat(3, 4, 6)]

    def players(self, *, team_id: int | None = None):
        return [_player(1), _player(2, "Other Player")]

    def player(self, player_id: int):
        return _player(player_id) if player_id in (1, 2) else None

    def teams(self):
        return [SimpleNamespace(team_id=1, team_name="Team One", short_name="ONE", strength=3)]

    def gameweeks(self):
        return [SimpleNamespace(gameweek_id=1), SimpleNamespace(gameweek_id=2)]

    def player_fixture_stats(self, *, player_id=None, gameweek_id=None, season=None):
        return self.rows if player_id == 1 else [] 

    def fixtures(self, *, gameweek_id=None):
        return []


@pytest.fixture
def tools(monkeypatch):
    import fpl_data

    monkeypatch.setattr(fpl_data, "FPLDataService", FakeService)
    return {item.name: item for item in build_tools(AgentConfig(db_path=Path("unused.duckdb")))}


def test_tools_use_service_and_expose_typed_player_fields(tools):
    result = json.loads(tools["fpl_get_player"].invoke({"player_id": 1}))

    assert result["player_id"] == 1
    assert result["name"] == "Test Player"
    assert result["chance_of_playing_next_round"] is None
    assert result["updated_at"] == "2026-12-01T00:00:00+00:00"


def test_recent_stats_aggregate_double_gameweek_and_preserve_zero(tools):
    result = json.loads(
        tools["fpl_get_player_recent_stats"].invoke({"player_id": 1, "last_n_gameweeks": 3})
    )

    double_gameweek = result["gameweeks"][1]
    assert double_gameweek["gameweek_id"] == 2
    assert double_gameweek["fixture_count"] == 2
    assert double_gameweek["points"] == 8
    assert double_gameweek["goals"] == 0


def test_compare_players_returns_same_window_and_clear_missing_player(tools):
    result = json.loads(
        tools["fpl_compare_players"].invoke({"player_ids": [1, 2], "last_n_gameweeks": 2})
    )

    assert result["players"][0]["points"] == 14
    assert result["players"][1]["points"] is None
    missing = json.loads(tools["fpl_get_player"].invoke({"player_id": 99}))
    assert missing == {"error": "player_not_found", "player_id": 99}


def test_invalid_tool_arguments_are_rejected(tools):
    with pytest.raises(ValueError):
        tools["fpl_get_player"].invoke({"player_id": 0})
    with pytest.raises(ValueError):
        tools["fpl_list_players"].invoke({"limit": 101})


def test_demo_mode_stays_deterministic_and_does_not_expose_live_tools():
    demo_tools = build_tools(AgentConfig(demo=True))

    assert [item.name for item in demo_tools] == ["fpl_data_overview"]
    assert json.loads(demo_tools[0].invoke({}))["source"].startswith("deterministic demo")
