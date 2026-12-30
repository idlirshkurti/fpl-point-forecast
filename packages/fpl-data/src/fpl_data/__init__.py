"""Shared FPL API, ingestion, persistence and typed data-access package."""

from fpl_data.api import FPLClient, save_snapshot
from fpl_data.db import (
    DEFAULT_DB_PATH,
    DatabaseConfigurationError,
    MotherDuckConnectionError,
    connect_database,
    initialize_database,
)
from fpl_data.ingestion import (
    DEFAULT_HISTORICAL_RAW_DIR,
    DuplicateHistoricalFixtureError,
    HistoricalDataError,
    HistoricalFixtureStatsError,
    VaastavHistoricalImporter,
    ingest_current_data,
    load_historical_player_fixture_stats,
)
from fpl_data.normalization import (
    HistoricalGameweek,
    HistoricalIdentityError,
    HistoricalIdentityMapping,
    HistoricalPlayer,
    HistoricalTeam,
    normalize_gameweek,
    normalize_player,
    normalize_team,
)
from fpl_data.quality import validate_historical_dataset
from fpl_data.repositories import FPLRepository
from fpl_data.service import FPLDataService

__all__ = [
    "DEFAULT_DB_PATH",
    "DatabaseConfigurationError",
    "MotherDuckConnectionError",
    "DEFAULT_HISTORICAL_RAW_DIR",
    "FPLClient",
    "FPLDataService",
    "FPLRepository",
    "HistoricalDataError",
    "HistoricalFixtureStatsError",
    "DuplicateHistoricalFixtureError",
    "HistoricalGameweek",
    "HistoricalIdentityError",
    "HistoricalIdentityMapping",
    "HistoricalPlayer",
    "HistoricalTeam",
    "VaastavHistoricalImporter",
    "connect_database",
    "ingest_current_data",
    "initialize_database",
    "load_historical_player_fixture_stats",
    "normalize_gameweek",
    "normalize_player",
    "normalize_team",
    "save_snapshot",
    "validate_historical_dataset",
]
