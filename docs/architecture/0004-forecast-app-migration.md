# ADR 0004: Move the forecasting CLI into the forecast application

- **Status:** Implemented
- **Date:** 2026-12-29
- **Issue:** [#11 — Move the forecasting application into apps/forecast](https://github.com/idlirshkurti/fpl-point-forecast/issues/11)

## Context

The uv workspace and shared fpl-data package are in place. At this point the only forecast-specific executable implementation is the Typer CLI; model training, feature engineering, backtesting and prediction modules have not yet been implemented. Their requirements remain tracked in the forecasting workstream and must not be fabricated as part of a structural migration.

## Decision

Move the CLI implementation to apps/forecast/src/fpl_forecast_app/cli.py. It imports the shared API-independent operations from fpl_data directly:

- status reports the shared data package's default database path.
- init-db calls the shared database initializer.
- ingest calls the shared current-reference-data ingestion service.

The root project remains an installable compatibility layer for the existing public command and import paths:

- The root fpl-forecast console script continues to resolve to fpl_forecast.cli:app.
- fpl_forecast.cli re-exports the app's Typer application.
- Existing fpl_forecast.api, db and ingestion shims remain unchanged and continue to re-export fpl_data implementations.

The root project depends on the workspace app so the compatibility command works after a normal root-project sync. The app declares its own runtime dependencies (fpl-data and Typer) and optional model/visualization extras. Root extras remain temporarily available for backwards compatibility.

## Testing and migration boundaries

- Add app-level CLI tests for all three commands and the root CLI alias.
- Include app tests in the root pytest configuration and verify the app can be imported as its own workspace member.
- Keep the existing data package implementation, database schema, paths and tests unchanged.
- Do not move historical data acquisition, feature engineering, training, evaluation or model code in this issue; those modules do not exist yet. Their implementation remains scoped to the existing forecasting issues.
- Do not add LangGraph or agent dependencies.

## Consequences

The forecast application now owns its executable interface and can grow without placing forecast-specific code in the root compatibility package. Existing developer commands and import paths continue to work during the incremental migration. Once downstream users have migrated, a later cleanup may remove root compatibility shims and duplicated root extras in a separate reviewed change.
