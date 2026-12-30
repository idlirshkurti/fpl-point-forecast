"""Environment-backed configuration for the FPL agent."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AgentConfig:
    """Runtime configuration; credentials are read from the environment."""

    provider: str = "openai"
    model: str = "gpt-4o-mini"
    temperature: float = 0.0
    db_path: Path = Path("data/fpl.duckdb")
    checkpoint_path: Path = Path("data/agent-checkpoints.sqlite")
    demo: bool = False
    ollama_base_url: str = "http://localhost:11434"

    @classmethod
    def from_env(cls, *, demo: bool = False) -> AgentConfig:
        """Load settings without reading or persisting secret values elsewhere."""
        provider = os.getenv("FPL_AGENT_PROVIDER", "openai").strip().lower()
        default_model = "llama3.2" if provider == "ollama" else "gpt-4o-mini"
        return cls(
            provider=provider,
            model=os.getenv("FPL_AGENT_MODEL", default_model),
            temperature=float(os.getenv("FPL_AGENT_TEMPERATURE", "0")),
            db_path=Path(os.getenv("FPL_DB_PATH", "data/fpl.duckdb")),
            checkpoint_path=Path(
                os.getenv("FPL_AGENT_CHECKPOINT_PATH", "data/agent-checkpoints.sqlite")
            ),
            demo=demo,
            ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        )
