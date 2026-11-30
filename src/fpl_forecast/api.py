"""Minimal client for the public FPL API."""
from pathlib import Path
import json
from datetime import datetime, timezone
import httpx

BASE_URL = "https://fantasy.premierleague.com/api"

class FPLClient:
    """Fetch JSON from public FPL endpoints."""
    def __init__(self, timeout: float = 30.0) -> None:
        self.client = httpx.Client(timeout=timeout, headers={"User-Agent": "fpl-point-forecast/0.1"})

    def get_json(self, endpoint: str) -> dict | list:
        response = self.client.get(f"{BASE_URL}/{endpoint.lstrip('/')}")
        response.raise_for_status()
        return response.json()

    def bootstrap(self) -> dict:
        return self.get_json("bootstrap-static/")

    def fixtures(self) -> list:
        return self.get_json("fixtures/")

    def player_history(self, player_id: int) -> dict:
        return self.get_json(f"element-summary/{player_id}/")

    def close(self) -> None:
        self.client.close()

def save_snapshot(payload: dict | list, path: str | Path) -> Path:
    """Save payload to a timestamped raw JSON snapshot."""
    out = Path(path)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = out / f"snapshot_{stamp}.json"
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target
