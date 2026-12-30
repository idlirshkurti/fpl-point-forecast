# ADR 0006: Acquire historical FPL source snapshots

- **Status:** Implemented
- **Date:** 2026-12-30
- **Issue:** [#2 — Add historical FPL season data acquisition](https://github.com/idlirshkurti/fpl-point-forecast/issues/2)

## Decision

Use the public [Vaastav Fantasy Premier League dataset](https://github.com/vaastav/Fantasy-Premier-League) as the initial free historical source. Discover available seasons from a commit-pinned Git tree and require users to select seasons explicitly. Preserve source CSVs without transforming them in this acquisition step.

For each selected season, acquire:

- `cleaned_players.csv` (required season-level player summary)
- `gws/gwN.csv` for every published gameweek (required; these rows include player element IDs, fixture IDs and points)
- `fixtures.csv` and `teams.csv` when the source provides them (optional for older seasons)

The importer intentionally does not download the redundant `gws/merged_gw.csv` or per-player duplicate files. The individual gameweek files retain fixture identifiers and are the preferred input for the later fixture-grain normalization stage.

## Snapshot and idempotency

- Pin every import to the upstream Git commit SHA returned by GitHub.
- Store files under `data/raw/historical/vaastav-fpl/{season}/{commit_sha}/`.
- Record the source repository, branch, commit, tree, season, retrieval timestamp, source URL, SHA-256 and byte size in `manifest.json`.
- Never overwrite an existing raw file. Re-running against the same source commit verifies hashes and reuses identical files; a changed upstream commit creates a new immutable snapshot directory.
- Keep this acquisition stage separate from DuckDB loading and normalization.

## Coverage and limitations

The upstream repository currently contains seasons from 2016-17 through 2026-27. The current season is partial and must not be mistaken for a completed training season. Earlier seasons 2016-17 and 2017-18 do not include a separate `fixtures.csv`; the gameweek CSVs still contain fixture IDs. A `teams.csv` file is also absent in some early seasons. The season inventory reports these optional files rather than silently fabricating them.

The upstream maintainer states that weekly updates stopped after 2024-25 and that subsequent seasons receive three major updates (season start, January transfer window and season end). The importer therefore captures the current published repository snapshot; it does not promise that an in-progress season is up to date.

The repository's LICENSE grants MIT terms for its software but explicitly says the data is property of Fantasy Premier League and Understat and is not owned by the maintainer. This is not a blanket data licence. Preserve attribution, check the relevant data-provider terms before redistribution or commercial use, and do not interpret a free GitHub download as a licence to republish the data.

The source's `xP` field is derived from FPL's `ep_this` and may have been collected after the gameweek. It is potentially post-match and must not be used unshifted as a pre-deadline feature. Raw acquisition preserves it for audit; feature engineering must explicitly exclude it or establish a leakage-safe lag.

## Consequences

The repository has a reproducible and auditable raw historical source layer. The next stages can normalize player/team identifiers and load fixture-grain statistics without coupling acquisition to the database schema.
