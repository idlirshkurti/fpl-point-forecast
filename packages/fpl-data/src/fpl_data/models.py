"""Typed read models exposed by the shared FPL data layer."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Player:
    player_id: int
    first_name: str | None
    second_name: str | None
    web_name: str | None
    team_id: int | None
    position_id: int | None
    now_cost: int | None
    status: str | None
    chance_of_playing_next_round: int | None
    minutes: int | None
    total_points: int | None
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class Team:
    team_id: int
    team_name: str
    short_name: str
    strength: int | None


@dataclass(frozen=True, slots=True)
class Gameweek:
    gameweek_id: int
    name: str | None
    deadline_time: datetime | None
    finished: bool | None
    is_current: bool | None
    is_next: bool | None


@dataclass(frozen=True, slots=True)
class Fixture:
    fixture_id: int
    gameweek_id: int | None
    team_h: int | None
    team_a: int | None
    kickoff_time: datetime | None
    finished: bool | None
    team_h_score: int | None
    team_a_score: int | None
    team_h_difficulty: int | None
    team_a_difficulty: int | None


@dataclass(frozen=True, slots=True)
class PlayerFixtureStat:
    season: str
    player_id: int
    fixture_id: int
    gameweek_id: int | None
    minutes: int | None
    total_points: int | None
    goals_scored: int | None
    assists: int | None
    clean_sheets: int | None
    bonus: int | None
    bps: int | None
    yellow_cards: int | None
    red_cards: int | None
    saves: int | None
    penalties_saved: int | None
    penalties_missed: int | None
    own_goals: int | None
    value: int | None
    was_home: bool | None
    opponent_team: int | None
