"""Opt-in smoke tests against a dedicated MotherDuck test database."""

from __future__ import annotations

import os

import pytest

from fpl_data import FPLDataService, initialize_database

TEST_DATABASE = os.getenv("FPL_MOTHERDUCK_TEST_DATABASE")
pytestmark = pytest.mark.skipif(
    not os.getenv("MOTHERDUCK_TOKEN") or not TEST_DATABASE,
    reason=(
        "Set MOTHERDUCK_TOKEN and FPL_MOTHERDUCK_TEST_DATABASE to run "
        "MotherDuck integration tests."
    ),
)


def test_motherduck_initializes_schema_and_runs_service_queries(monkeypatch):
    """Exercise schema creation and typed reads without touching the live DB."""
    assert TEST_DATABASE is not None
    monkeypatch.setenv("FPL_DB_BACKEND", "motherduck")
    monkeypatch.setenv("FPL_MOTHERDUCK_DATABASE", TEST_DATABASE)

    initialize_database()
    service = FPLDataService()

    assert isinstance(service.players(), list)
    assert isinstance(service.teams(), list)
    assert isinstance(service.gameweeks(), list)
    assert isinstance(service.fixtures(), list)
