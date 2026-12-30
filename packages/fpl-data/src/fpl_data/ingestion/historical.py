"""Acquire immutable historical FPL CSV snapshots from Vaastav's public dataset.

The importer deliberately preserves source CSVs. Normalization and database loading
belong to later pipeline stages so that raw source data remains auditable.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

SOURCE_REPOSITORY = "vaastav/Fantasy-Premier-League"
SOURCE_BRANCH = "master"
SOURCE_API = f"https://api.github.com/repos/{SOURCE_REPOSITORY}"
SOURCE_RAW = f"https://raw.githubusercontent.com/{SOURCE_REPOSITORY}/{SOURCE_BRANCH}"
DEFAULT_HISTORICAL_RAW_DIR = Path("data/raw/historical")
SEASON_PATTERN = re.compile(r"^\d{4}-\d{2}$")
SEASON_PATH_PATTERN = re.compile(r"^data/(\d{4}-\d{2})/(.+)$")
GAMEWEEK_PATH_PATTERN = re.compile(r"^gws/gw\d+\.csv$")


class HistoricalDataError(RuntimeError):
    """Raised when the upstream historical dataset is missing or malformed."""


@dataclass(frozen=True, slots=True)
class HistoricalSeason:
    """Files available for one season in the upstream repository."""

    season: str
    gameweek_file_count: int
    has_fixtures: bool
    has_teams: bool


@dataclass(frozen=True, slots=True)
class _SourceSnapshot:
    commit_sha: str
    tree_sha: str
    paths_by_season: dict[str, tuple[str, ...]]


class VaastavHistoricalImporter:
    """Download selected season CSVs and preserve commit-pinned raw snapshots."""

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        retries: int = 2,
    ) -> None:
        self._owns_client = client is None
        self.client = client or httpx.Client(
            timeout=60.0,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "fpl-point-forecast/0.1",
            },
        )
        self.retries = retries
        self._snapshot: _SourceSnapshot | None = None

    def close(self) -> None:
        """Close the HTTP client when this importer created it."""
        if self._owns_client:
            self.client.close()

    def __enter__(self) -> VaastavHistoricalImporter:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _get(self, url: str) -> httpx.Response:
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                response = self.client.get(url)
                response.raise_for_status()
                return response
            except httpx.HTTPStatusError as exc:
                last_error = exc
                status = exc.response.status_code
                if status != 429 and status < 500:
                    raise
                if attempt >= self.retries:
                    raise
                retry_after = exc.response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.isdigit() else 2**attempt
                time.sleep(min(delay, 8))
            except httpx.TransportError as exc:
                last_error = exc
                if attempt >= self.retries:
                    raise
                time.sleep(min(2**attempt, 8))
        raise HistoricalDataError(f"Unable to retrieve {url}: {last_error}")

    def _source_snapshot(self) -> _SourceSnapshot:
        if self._snapshot is not None:
            return self._snapshot

        commit_response = self._get(f"{SOURCE_API}/commits/{SOURCE_BRANCH}")
        commit = commit_response.json()
        try:
            commit_sha = str(commit["sha"])
            tree_sha = str(commit["commit"]["tree"]["sha"])
        except (KeyError, TypeError) as exc:
            raise HistoricalDataError("Upstream GitHub commit response is malformed") from exc

        tree_response = self._get(f"{SOURCE_API}/git/trees/{tree_sha}?recursive=1")
        tree = tree_response.json()
        if tree.get("truncated"):
            raise HistoricalDataError(
                "Upstream Git tree was truncated; refusing an incomplete season inventory"
            )
        entries = tree.get("tree")
        if not isinstance(entries, list):
            raise HistoricalDataError("Upstream Git tree response is malformed")

        grouped: dict[str, list[str]] = {}
        for entry in entries:
            path = entry.get("path")
            if not isinstance(path, str) or entry.get("type") != "blob":
                continue
            match = SEASON_PATH_PATTERN.match(path)
            if match:
                grouped.setdefault(match.group(1), []).append(match.group(2))

        self._snapshot = _SourceSnapshot(
            commit_sha=commit_sha,
            tree_sha=tree.get("sha", tree_sha),
            paths_by_season={season: tuple(sorted(paths)) for season, paths in grouped.items()},
        )
        return self._snapshot

    def list_seasons(self) -> list[HistoricalSeason]:
        """Return seasons and source-file coverage available at the pinned commit."""
        snapshot = self._source_snapshot()
        seasons: list[HistoricalSeason] = []
        for season, paths in sorted(snapshot.paths_by_season.items()):
            gameweeks = [path for path in paths if GAMEWEEK_PATH_PATTERN.match(path)]
            if "cleaned_players.csv" not in paths or not gameweeks:
                continue
            seasons.append(
                HistoricalSeason(
                    season=season,
                    gameweek_file_count=len(gameweeks),
                    has_fixtures="fixtures.csv" in paths,
                    has_teams="teams.csv" in paths,
                )
            )
        return seasons

    @staticmethod
    def _selected_files(paths: tuple[str, ...], season: str) -> list[str]:
        if "cleaned_players.csv" not in paths:
            raise HistoricalDataError(
                f"Season {season} is incomplete: cleaned_players.csv is missing"
            )
        gameweeks = sorted(path for path in paths if GAMEWEEK_PATH_PATTERN.match(path))
        if not gameweeks:
            raise HistoricalDataError(f"Season {season} is incomplete: no gws/gwN.csv files")
        selected = ["cleaned_players.csv", *gameweeks]
        for optional in ("fixtures.csv", "teams.csv"):
            if optional in paths:
                selected.append(optional)
        return selected

    @staticmethod
    def _validate_csv(content: bytes, path: str) -> None:
        try:
            text = content.decode("utf-8-sig")
            reader = csv.reader(io.StringIO(text), strict=True)
            header = next(reader, None)
            rows = list(reader)
        except (UnicodeDecodeError, csv.Error) as exc:
            raise HistoricalDataError(f"Malformed CSV file: {path}") from exc
        if not header or any(not column.strip() for column in header):
            raise HistoricalDataError(f"CSV file has an empty or invalid header: {path}")
        for row_number, row in enumerate(rows, start=2):
            if row and len(row) != len(header):
                raise HistoricalDataError(
                    f"Malformed CSV row {row_number} in {path}: "
                    f"expected {len(header)} columns, found {len(row)}"
                )
        columns = set(header)
        if path == "cleaned_players.csv" and "total_points" not in columns:
            raise HistoricalDataError(f"cleaned_players.csv has no total_points column for {path}")
        if GAMEWEEK_PATH_PATTERN.match(path) and not {
            "element",
            "fixture",
            "total_points",
        } <= columns:
            raise HistoricalDataError(
                f"{path} must contain element, fixture and total_points columns"
            )
        if path == "fixtures.csv" and not {"id", "event"} <= columns:
            raise HistoricalDataError("fixtures.csv must contain id and event columns")

    @staticmethod
    def _write_immutable(path: Path, content: bytes, digest: str) -> bool:
        """Write bytes once; return False when an identical immutable file exists."""
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            existing_digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if existing_digest != digest:
                raise HistoricalDataError(
                    f"Refusing to overwrite immutable raw file with different content: {path}"
                )
            return False
        temporary = path.with_name(f".{path.name}.tmp")
        temporary.write_bytes(content)
        temporary.replace(path)
        return True

    def import_seasons(
        self,
        seasons: list[str] | tuple[str, ...],
        *,
        output_dir: str | Path = DEFAULT_HISTORICAL_RAW_DIR,
    ) -> dict[str, Any]:
        """Download explicitly selected seasons into commit-pinned immutable folders."""
        selected_seasons = list(dict.fromkeys(seasons))
        if not selected_seasons:
            raise ValueError("Select at least one season explicitly")
        invalid = [season for season in selected_seasons if not SEASON_PATTERN.fullmatch(season)]
        if invalid:
            raise ValueError(f"Invalid season format: {', '.join(invalid)}")

        snapshot = self._source_snapshot()
        available = set(snapshot.paths_by_season)
        missing = [season for season in selected_seasons if season not in available]
        if missing:
            raise HistoricalDataError(
                f"Unsupported season(s): {', '.join(missing)}. "
                "Run 'fpl-forecast historical list-seasons' to see available seasons."
            )

        root = Path(output_dir)
        totals = {"seasons": [], "files_downloaded": 0, "files_reused": 0}
        for season in selected_seasons:
            paths = snapshot.paths_by_season[season]
            selected_paths = self._selected_files(paths, season)
            season_root = root / "vaastav-fpl" / season / snapshot.commit_sha
            manifest_path = season_root / "manifest.json"
            manifest_files: list[dict[str, Any]] = []

            for relative_path in selected_paths:
                source_url = f"{SOURCE_RAW}/data/{season}/{relative_path}"
                response = self._get(source_url)
                content = response.content
                self._validate_csv(content, relative_path)
                digest = hashlib.sha256(content).hexdigest()
                target = season_root / relative_path
                created = self._write_immutable(target, content, digest)
                totals["files_downloaded" if created else "files_reused"] += 1
                manifest_files.append(
                    {
                        "path": relative_path,
                        "source_url": source_url,
                        "sha256": digest,
                        "size_bytes": len(content),
                    }
                )

            manifest = {
                "source_repository": SOURCE_REPOSITORY,
                "source_branch": SOURCE_BRANCH,
                "source_commit": snapshot.commit_sha,
                "source_tree": snapshot.tree_sha,
                "season": season,
                "retrieved_at_utc": datetime.now(UTC).isoformat(),
                "files": manifest_files,
            }
            if manifest_path.exists():
                existing = json.loads(manifest_path.read_text(encoding="utf-8"))
                expected = [
                    {key: item[key] for key in ("path", "source_url", "sha256", "size_bytes")}
                    for item in existing.get("files", [])
                ]
                if expected != manifest_files:
                    raise HistoricalDataError(
                        f"Existing manifest does not match upstream snapshot: {manifest_path}"
                    )
            else:
                manifest_path.parent.mkdir(parents=True, exist_ok=True)
                temporary = manifest_path.with_name(".manifest.json.tmp")
                temporary.write_text(
                    json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
                temporary.replace(manifest_path)

            totals["seasons"].append(
                {
                    "season": season,
                    "files": len(manifest_files),
                    "commit": snapshot.commit_sha,
                    "manifest": str(manifest_path),
                }
            )
        return totals
