"""Small, typed-data-layer-backed tools exposed to the agent."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import tool

from fpl_agent_app.config import AgentConfig


DEMO_OVERVIEW = {
    "source": "deterministic demo fixture (not live FPL data)",
    "players": 3,
    "teams": 2,
    "gameweeks": 2,
    "sample_players": ["Demo Forward", "Demo Midfielder", "Demo Goalkeeper"],
}


def build_tools(config: AgentConfig) -> list[Any]:
    """Build tools bound to the configured FPL data source."""

    @tool
    def fpl_data_overview() -> str:
        """Summarize the available FPL players, teams, and gameweeks."""
        if config.demo:
            return json.dumps(DEMO_OVERVIEW, sort_keys=True)

        from fpl_data import FPLDataService

        service = FPLDataService(config.db_path)
        overview = {
            "source": str(config.db_path),
            "players": len(service.players()),
            "teams": len(service.teams()),
            "gameweeks": len(service.gameweeks()),
        }
        return json.dumps(overview, sort_keys=True)

    return [fpl_data_overview]
