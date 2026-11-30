"""Resilient, read-only client for the public Fantasy Premier League API."""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

BASE_URL = "https://fantasy.premierleague.com/api/"
USER_AGENT = "fpl-point-forecast/0.1 (+https://github.com/idlirshkurti/fpl-point-forecast)"


class FPLClient:
    """Small synchronous API client with bounded retries and polite request pacing."""

    def __init__(
        self,
        timeout: float = 30.0,
        retries: int = 3,
        min_request_interval: float = 0.25,
        client: httpx.Client | None = None,
    ) -> None:
        self.retries = retries
        self.min_request_interval = min_request_interval
        self._last_request_at = 0.0
        self.client = client or httpx.Client(
            base_url=BASE_URL,
            timeout=timeout,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        self._owns_client = client is None

    def get_json(self, endpoint: str) -> dict[str, Any] | list[Any]:
        """GET an API endpoint and return its decoded JSON payload."""
        path = endpoint.lstrip("/")
        if path.startswith("http") or ".." in Path(path).parts:
            raise ValueError("Only relative FPL API endpoint paths are allowed")

        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            elapsed = time.monotonic() - self._last_request_at
            if elapsed < self.min_request_interval:
                time.sleep(self.min_request_interval - elapsed)
            try:
                response = self.client.get(path)
                self._last_request_at = time.monotonic()
                response.raise_for_status()
                return response.json()
            except (httpx.HTTPError, json.JSONDecodeError) as exc:
                last_error = exc
                retryable = not isinstance(exc, httpx.HTTPStatusError) or (
                    exc.response.status_code == 429 or exc.response.status_code >= 500
                )
                if not retryable or attempt >= self.retries:
                    raise
                time.sleep(min(2**attempt, 8))
        assert last_error is not None
        raise last_error

    def bootstrap(self) -> dict[str, Any]:
        payload = self.get_json("bootstrap-static/")
        if not isinstance(payload, dict) or not {"elements", "teams", "events"} <= payload.keys():
            raise ValueError("Unexpected bootstrap-static response shape")
        return payload

    def fixtures(self) -> list[dict[str, Any]]:
        payload = self.get_json("fixtures/")
        if not isinstance(payload, list):
            raise ValueError("Unexpected fixtures response shape")
        return payload

    def player_history(self, player_id: int) -> dict[str, Any]:
        if player_id <= 0:
            raise ValueError("player_id must be positive")
        payload = self.get_json(f"element-summary/{player_id}/")
        if not isinstance(payload, dict):
            raise ValueError("Unexpected element-summary response shape")
        return payload

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def __enter__(self) -> FPLClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def save_snapshot(payload: dict[str, Any] | list[Any], directory: str | Path, endpoint: str) -> tuple[Path, str]:
    """Persist an immutable raw JSON response and return its path and SHA-256 hash."""
    safe_endpoint = re.sub(r"[^a-zA-Z0-9_-]+", "_", endpoint.strip("/")) or "root"
    collected_at = datetime.now(timezone.utc)
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    target_dir = Path(directory) / "fpl" / safe_endpoint
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{collected_at.strftime('%Y%m%dT%H%M%S_%fZ')}_{digest[:12]}.json"
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target, digest
