"""Backward-compatible ingestion imports from :mod:`fpl_data.ingestion`."""

from fpl_data.ingestion import RAW_DIR, ingest_current_data

__all__ = ["RAW_DIR", "ingest_current_data"]
