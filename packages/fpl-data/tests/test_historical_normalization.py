"""Tests for season-aware historical FPL identity normalization."""

from __future__ import annotations

import pytest

from fpl_data.normalization.historical import (
    HistoricalIdentityError,
    HistoricalIdentityMapping,
    normalize_gameweek,
    normalize_player,
    normalize_team,
)


def test_player_source_id_is_scoped_to_season() -> None:
    first = normalize_player(
        {"id": "17", "first_name": "Alex", "second_name": "Smith", "team": "1"},
        season="2022-23",
    )
    second = normalize_player(
        {"id": "17", "first_name": "Alex", "second_name": "Smith", "team": "2"},
        season="2023-24",
    )

    assert first.source_player_id == second.source_player_id == 17
    assert first.season_player_key == "player:2022-23:17"
    assert second.season_player_key == "player:2023-24:17"
    assert first.season_player_key != second.season_player_key
    assert first.season_team_key == "team:2022-23:1"
    assert second.season_team_key == "team:2023-24:2"


def test_player_identity_does_not_depend_on_name_or_team() -> None:
    original = normalize_player(
        {"id": 8, "first_name": "João", "second_name": "Silva", "team": 3},
        season="2023-24",
    )
    renamed_and_transferred = normalize_player(
        {"id": 8, "first_name": "Joao", "second_name": "Silva", "team": 5},
        season="2023-24",
    )

    assert original.season_player_key == renamed_and_transferred.season_player_key
    assert original.season_team_key != renamed_and_transferred.season_team_key


def test_team_renames_remain_distinct_until_explicitly_mapped() -> None:
    old = normalize_team(
        {"id": 5, "name": "Old Town FC", "short_name": "OTF"},
        season="2022-23",
    )
    renamed = normalize_team(
        {"id": 5, "name": "New Town FC", "short_name": "NTF"},
        season="2023-24",
    )

    assert old.season_team_key == "team:2022-23:5"
    assert renamed.season_team_key == "team:2023-24:5"
    assert old.normalized_name != renamed.normalized_name


def test_gameweek_key_is_season_aware_and_accepts_round_alias() -> None:
    first = normalize_gameweek("1", season="2022-23", source_label="1")
    second = normalize_gameweek(1, season="2023-24")

    assert first.source_gameweek_id == second.source_gameweek_id == 1
    assert first.season_gameweek_key == "gameweek:2022-23:1"
    assert second.season_gameweek_key == "gameweek:2023-24:1"
    assert first.source_label == "1"
    assert second.source_label == "GW1"


def test_missing_or_invalid_source_ids_are_rejected() -> None:
    with pytest.raises(HistoricalIdentityError, match="player source id"):
        normalize_player({"first_name": "No", "second_name": "Id"}, season="2023-24")
    with pytest.raises(HistoricalIdentityError, match="consecutive season"):
        normalize_gameweek(1, season="2023-25")


def test_missing_team_mapping_can_be_recorded_as_unresolved() -> None:
    mapping = HistoricalIdentityMapping(
        entity_type="player",
        source_key="player:2023-24:17",
        canonical_key=None,
        mapping_status="unresolved",
        evidence="Names are not sufficient to distinguish two possible players.",
    )

    assert mapping.mapping_status == "unresolved"
    assert mapping.canonical_key is None


def test_confirmed_cross_season_mapping_requires_explicit_evidence() -> None:
    mapping = HistoricalIdentityMapping(
        entity_type="player",
        source_key="player:2023-24:17",
        canonical_key="player:canonical:42",
        mapping_status="confirmed",
        evidence="Manually verified against official FPL player history.",
        reviewed_by="data-maintainer",
    )

    assert mapping.canonical_key == "player:canonical:42"
    with pytest.raises(HistoricalIdentityError, match="require a canonical_key"):
        HistoricalIdentityMapping(
            entity_type="player",
            source_key="player:2023-24:17",
            canonical_key=None,
            mapping_status="confirmed",
            evidence="Insufficient evidence",
        )
