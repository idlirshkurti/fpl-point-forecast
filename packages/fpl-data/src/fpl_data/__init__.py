"""Shared FPL API, ingestion, persistence and typed data-access package."""

from fpl_data.api import FPLClient, save_snapshot
from fpl_data.db import DEFAULT_DB_PATH, connect_database, initialize_database
from fpl_data.ingestion import (
    DEFAULT_HISTORICAL_RAW_DIR,
    HistoricalDataError,
    VaastavHistoricalImporter,
    ingest_current_data,
)
from fpl_data.repositories import FPLRepository
from fpl_data.service import FPLDataService

__all__ = [
    "DEFAULT_DB_PATH",
    "DEFAULT_HISTORICAL_RAW_DIR",
    "FPLClient",
    "FPLDataService",
    "FPLRepository",
    "HistoricalDataError",
    "VaastavHistoricalImporter",
    "connect_database",
    "ingest_current_data",
    "initialize_database",
    "save_snapshot",
]
