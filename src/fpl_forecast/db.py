"""Backward-compatible imports; implementation lives in :mod:`fpl_data.db`."""

from fpl_data.db import DEFAULT_DB_PATH, SCHEMA, connect_database, initialize_database

__all__ = ["DEFAULT_DB_PATH", "SCHEMA", "connect_database", "initialize_database"]
