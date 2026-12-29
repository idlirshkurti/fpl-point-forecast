"""FPL data acquisition workflows."""

from fpl_data.ingestion.pipeline import RAW_DIR, ingest_current_data

__all__ = ["RAW_DIR", "ingest_current_data"]
