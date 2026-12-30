"""Season-aware normalization for Vaastav historical FPL identifiers.

Source IDs are retained exactly as received. Internal keys are scoped to a season;
cross-season identity is only represented by an explicit, reviewed mapping.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal


_SEASON_PATTERN = re.compile(r"^(?P<start>\d{4})-(?P<end>\d{2})$")


class HistoricalIdentityError(ValueError):
    """Raised when a historical source identity cannot be normalized safely."""


def _validate_season(season: str) -> str:
    match = _SEASON_PATTERN.fullmatch(season)
    if match is None:
        raise HistoricalIdentityError(
            f"Invalid season {season!r}; expected YYYY-YY (for example 2023-24)"
        )
    expected_end = (int(match.group("start")) + 1) % 100
    if int(match.group("end")) != expected_end:
        raise HistoricalIdentityError(f"Season {season!r} is not a consecutive season")
    return season


def _source_id(value: object, *, field: str) -> int:
    if isinstance(value, bool):
        raise HistoricalIdentityError(f"{field} must be a positive integer")
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise HistoricalIdentityError(f"{field} must be a positive integer") from exc
    if parsed <= 0 or str(value).strip() != str(parsed):
        raise HistoricalIdentityError(f"{field} must be a positive integer")
    return parsed


def normalize_name(value: object | None) -> str | None:
    """Return a conservative comparison form; never use it as an identity join."""
    if value is None:
        return None
    normalized = " ".join(unicodedata.normalize("NFKC", str(value)).casefold().split())
    return normalized or None


@dataclass(frozen=True, slots=True)
class HistoricalPlayer:
    season_player_key: str
    season: str
    source_player_id: int
    source_first_name: str | None
    source_second_name: str | None
    source_web_name: str | None
    normalized_name: str | None
    season_team_key: str | None


@dataclass(frozen=True, slots=True)
class HistoricalTeam:
    season_team_key: str
    season: str
    source_team_id: int
    source_team_name: str
    source_short_name: str | None
    normalized_name: str


@dataclass(frozen=True, slots=True)
class HistoricalGameweek:
    season_gameweek_key: str
    season: str
    source_gameweek_id: int
    source_label: str


@dataclass(frozen=True, slots=True)
class HistoricalIdentityMapping:
    """A human-reviewed link between a season-scoped key and a canonical identity.

    Set mapping_status="unresolved" when the evidence is insufficient. An unresolved
    mapping must not contain a canonical key and is deliberately not auto-resolved.
    """

    entity_type: Literal["player", "team"]
    source_key: str
    canonical_key: str | None
    mapping_status: Literal["confirmed", "unresolved"]
    evidence: str
    reviewed_by: str | None = None

    def __post_init__(self) -> None:
        if not self.source_key.strip():
            raise HistoricalIdentityError("Mapping source_key cannot be empty")
        if not self.evidence.strip():
            raise HistoricalIdentityError("Mapping evidence must explain the decision")
        if self.mapping_status == "confirmed" and not self.canonical_key:
            raise HistoricalIdentityError("Confirmed mappings require a canonical_key")
        if self.mapping_status == "unresolved" and self.canonical_key is not None:
            raise HistoricalIdentityError("Unresolved mappings cannot have a canonical_key")


def normalize_player(
    record: Mapping[str, object],
    *,
    season: str,
) -> HistoricalPlayer:
    """Normalize one cleaned_players.csv row into a season-scoped player identity."""
    season = _validate_season(season)
    raw_id = record.get("id", record.get("element"))
    player_id = _source_id(raw_id, field="player source id")
    first_name = _optional_text(record.get("first_name"))
    second_name = _optional_text(record.get("second_name"))
    web_name = _optional_text(record.get("web_name"))
    full_name = " ".join(part for part in (first_name, second_name) if part) or web_name
    team_value = record.get("team", record.get("team_id"))
    team_id = (
        None
        if team_value in (None, "")
        else _source_id(team_value, field="team source id")
    )
    return HistoricalPlayer(
        season_player_key=f"player:{season}:{player_id}",
        season=season,
        source_player_id=player_id,
        source_first_name=first_name,
        source_second_name=second_name,
        source_web_name=web_name,
        normalized_name=normalize_name(full_name),
        season_team_key=f"team:{season}:{team_id}" if team_id is not None else None,
    )


def normalize_team(
    record: Mapping[str, object],
    *,
    season: str,
) -> HistoricalTeam:
    """Normalize one teams.csv row into a season-scoped team identity."""
    season = _validate_season(season)
    team_id = _source_id(record.get("id"), field="team source id")
    name = _required_text(record.get("name"), field="team name")
    short_name = _optional_text(record.get("short_name"))
    normalized = normalize_name(name)
    assert normalized is not None
    return HistoricalTeam(
        season_team_key=f"team:{season}:{team_id}",
        season=season,
        source_team_id=team_id,
        source_team_name=name,
        source_short_name=short_name,
        normalized_name=normalized,
    )


def normalize_gameweek(
    source_gameweek_id: object,
    *,
    season: str,
    source_label: object | None = None,
) -> HistoricalGameweek:
    """Normalize an FPL event/round number into a season-scoped gameweek key."""
    season = _validate_season(season)
    gameweek_id = _source_id(source_gameweek_id, field="gameweek source id")
    label = _optional_text(source_label) or f"GW{gameweek_id}"
    return HistoricalGameweek(
        season_gameweek_key=f"gameweek:{season}:{gameweek_id}",
        season=season,
        source_gameweek_id=gameweek_id,
        source_label=label,
    )


def _optional_text(value: object | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _required_text(value: object | None, *, field: str) -> str:
    text = _optional_text(value)
    if text is None:
        raise HistoricalIdentityError(f"{field} is required")
    return text
