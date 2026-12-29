"""Backward-compatible imports; implementation lives in :mod:`fpl_data.api`."""

from fpl_data.api import BASE_URL, USER_AGENT, FPLClient, save_snapshot

__all__ = ["BASE_URL", "USER_AGENT", "FPLClient", "save_snapshot"]
