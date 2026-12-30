"""Tests for commit-pinned, immutable historical FPL acquisition."""

from __future__ import annotations

import json

import httpx
import pytest

from fpl_data.ingestion.historical import (
    HistoricalDataError,
    VaastavHistoricalImporter,
)

COMMIT_SHA = "a" * 40
TREE_SHA = "b" * 40
GW_CSV = b"element,fixture,total_points,round\n10,100,6,1\n"
PLAYERS_CSV = b"first_name,second_name,total_points\nTest,Player,100\n"


def make_client(
    *,
    gameweek_content: bytes = GW_CSV,
    include_players: bool = True,
    fail_gameweek: bool = False,
) -> httpx.Client:
    requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        if request.url.path.endswith("/commits/master"):
            return httpx.Response(
                200,
                json={"sha": COMMIT_SHA, "commit": {"tree": {"sha": TREE_SHA}}},
            )
        if request.url.path.endswith(f"/git/trees/{TREE_SHA}"):
            paths = ["data/2023-24/gws/gw1.csv"]
            if include_players:
                paths.append("data/2023-24/cleaned_players.csv")
            return httpx.Response(
                200,
                json={
                    "sha": TREE_SHA,
                    "truncated": False,
                    "tree": [{"path": path, "type": "blob"} for path in paths],
                },
            )
        if request.url.host == "raw.githubusercontent.com":
            if request.url.path.endswith("/cleaned_players.csv") and include_players:
                return httpx.Response(200, content=PLAYERS_CSV)
            if request.url.path.endswith("/gw1.csv"):
                if fail_gameweek:
                    return httpx.Response(404)
                return httpx.Response(200, content=gameweek_content)
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_lists_available_seasons_and_source_coverage() -> None:
    with VaastavHistoricalImporter(client=make_client()) as importer:
        seasons = importer.list_seasons()

    assert len(seasons) == 1
    assert seasons[0].season == "2023-24"
    assert seasons[0].gameweek_file_count == 1
    assert seasons[0].has_fixtures is False


def test_import_preserves_csvs_and_provenance_manifest(tmp_path) -> None:
    with VaastavHistoricalImporter(client=make_client()) as importer:
        result = importer.import_seasons(["2023-24"], output_dir=tmp_path)

    assert result["files_downloaded"] == 2
    assert result["files_reused"] == 0
    season_root = tmp_path / "vaastav-fpl" / "2023-24" / COMMIT_SHA
    assert (season_root / "cleaned_players.csv").read_bytes() == PLAYERS_CSV
    assert (season_root / "gws" / "gw1.csv").read_bytes() == GW_CSV
    manifest = json.loads((season_root / "manifest.json").read_text())
    assert manifest["source_commit"] == COMMIT_SHA
    assert manifest["season"] == "2023-24"
    assert {item["path"] for item in manifest["files"]} == {
        "cleaned_players.csv",
        "gws/gw1.csv",
    }
    assert all(len(item["sha256"]) == 64 for item in manifest["files"])


def test_repeat_import_reuses_immutable_files(tmp_path) -> None:
    with VaastavHistoricalImporter(client=make_client()) as importer:
        first = importer.import_seasons(["2023-24"], output_dir=tmp_path)
        second = importer.import_seasons(["2023-24"], output_dir=tmp_path)

    assert first["files_downloaded"] == 2
    assert second["files_downloaded"] == 0
    assert second["files_reused"] == 2


def test_missing_season_is_reported_instead_of_treated_as_empty(tmp_path) -> None:
    with VaastavHistoricalImporter(client=make_client()) as importer:
        with pytest.raises(HistoricalDataError, match="Unsupported season"):
            importer.import_seasons(["2015-16"], output_dir=tmp_path)


def test_missing_required_season_file_is_rejected() -> None:
    with VaastavHistoricalImporter(client=make_client(include_players=False)) as importer:
        with pytest.raises(HistoricalDataError, match="cleaned_players.csv is missing"):
            importer.import_seasons(["2023-24"])


def test_malformed_gameweek_csv_is_rejected_before_write(tmp_path) -> None:
    malformed = b"player,points\nTest,4\n"
    with VaastavHistoricalImporter(client=make_client(gameweek_content=malformed)) as importer:
        with pytest.raises(HistoricalDataError, match="must contain element, fixture"):
            importer.import_seasons(["2023-24"], output_dir=tmp_path)

    assert not list(tmp_path.rglob("gw1.csv"))


def test_malformed_csv_row_is_rejected(tmp_path) -> None:
    malformed = b"element,fixture,total_points" + bytes([10]) + b'10,100,"unterminated' + bytes([10])
    with VaastavHistoricalImporter(client=make_client(gameweek_content=malformed)) as importer:
        with pytest.raises(HistoricalDataError, match="Malformed CSV file"):
            importer.import_seasons(["2023-24"], output_dir=tmp_path)


def test_missing_upstream_file_fails_clearly(tmp_path) -> None:
    with VaastavHistoricalImporter(client=make_client(fail_gameweek=True)) as importer:
        with pytest.raises(httpx.HTTPStatusError):
            importer.import_seasons(["2023-24"], output_dir=tmp_path)
