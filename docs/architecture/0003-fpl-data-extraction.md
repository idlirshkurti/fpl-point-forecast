# ADR 0003: Extract the shared FPL data package

- **Status:** Implemented
- **Date:** 2026-12-29
- **Issue:** [#10 — Extract the reusable FPL data layer](https://github.com/idlirshkurti/fpl-point-forecast/issues/10)

## Decision

Move the official FPL API client, immutable raw snapshot writer, DuckDB connection/schema, and current reference-data ingestion into the installable `packages/fpl-data` workspace member.

Expose stable typed read models and a repository/service interface for players, teams, gameweeks, fixtures and player-fixture facts. Both the forecast and future agent applications use this package rather than maintaining separate data clients or database implementations.

## Boundaries

- `fpl-data` owns acquisition, persistence, ingestion, typed read models and read repositories.
- It has no LangChain, LangGraph or forecasting-model dependencies.
- The root `fpl-forecast` CLI remains in place for this migration step.
- Existing `fpl_forecast.api`, `fpl_forecast.db` and `fpl_forecast.ingestion` import paths are thin compatibility shims.
- Forecast-specific code migration remains issue #11.

## Compatibility and data safety

- Preserve the default database path `data/fpl.duckdb` and raw snapshot path `data/raw/fpl/`.
- Preserve all existing DuckDB table definitions and player-fixture grain; no database migration is required.
- Preserve immutable raw snapshots and one audit row per fetched collection.
- Preserve idempotent dimension upserts. Repeated ingestion may create new raw snapshots and audit rows, as each run is a distinct collection event.
- Move the API, database and ingestion tests alongside the package and add typed repository/service coverage.

## Consequences

The data implementation can now be installed and consumed independently by workspace applications. The compatibility shims are intentionally temporary and can be removed after issue #11 migrates the CLI and all callers.
