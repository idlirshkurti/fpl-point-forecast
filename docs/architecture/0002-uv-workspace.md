# ADR 0002: uv workspace configuration

- **Status:** Implemented
- **Date:** 2026-12-29
- **Issue:** [#9 — Configure the uv workspace and monorepo CI foundation](https://github.com/idlirshkurti/fpl-point-forecast/issues/9)

## Decision

Keep the existing root project, `fpl-point-forecast`, as an installable project and as the uv workspace root. It retains the public `fpl-forecast` console command and legacy `fpl_forecast` import package as compatibility entry points. The command implementation now belongs to `apps/forecast`.

The initial workspace had two members; ADR 0005 subsequently added the agent app. The current workspace members are:

- `packages/fpl-data` — shared API, ingestion, persistence and typed data access.
- `apps/forecast` — forecasting application, CLI, and future feature engineering, training, evaluation and prediction use cases.
- `apps/agent` — LangGraph conversational FPL assistant, added in issue #12 and documented in ADR 0005.

The forecast application depends on `fpl-data` through an explicit uv workspace source. The root project also depends on the forecast app so its compatibility console script can delegate to the app implementation.

Do not create speculative analytics/domain packages. The agent application is implemented separately under `apps/agent` and consumes the shared data package.

## Compatibility and tooling

- Python remains >=3.12, with the repository's `.python-version` pin retained.
- One root `uv.lock` resolves the root project and all workspace members. It is generated and maintained by uv, not hand-edited.
- The root project's `fpl-forecast` command delegates to `fpl_forecast_app.cli:app` through a thin compatibility shim.
- The root `fpl_forecast.api`, `db`, and `ingestion` modules remain compatibility shims for callers of the old import paths.
- The forecast app declares its own CLI runtime dependency and optional `model`/`viz` extras. Root extras are retained temporarily for compatibility.
- `uv sync --all-packages --dev` installs the root project and all workspace members.
- CI resolves the workspace lockfile with `uv lock`, installs all workspace members using `uv sync --all-packages --locked --dev`, checks the forecast and agent package imports and CLIs, and runs formatting, lint and tests.
- CI uses read-only repository permissions. Lock resolution is performed in the runner; the committed lockfile is not auto-committed.

## Migration boundary

The package boundaries were introduced in issues #9 and #10. Issue #11 moved the CLI implementation and its tests into `apps/forecast` without moving or duplicating the data implementation. Future forecasting features, training, evaluation and prediction code belong in the app as those modules are implemented.
