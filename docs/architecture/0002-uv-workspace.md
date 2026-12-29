# ADR 0002: uv workspace configuration

- **Status:** Implemented
- **Date:** 2026-12-29
- **Issue:** [#9 — Configure the uv workspace and monorepo CI foundation](https://github.com/idlirshkurti/fpl-point-forecast/issues/9)

## Decision

Keep the existing root project, `fpl-point-forecast`, as an installable project and as the uv workspace root. It remains responsible for the current `fpl-forecast` console script and existing source package until the forecast application is migrated in issue #11.

Declare two initial workspace members:

- `packages/fpl-data` — the shared data package, whose implementation will be extracted in issue #10.
- `apps/forecast` — the forecast application boundary, whose implementation will be moved in issue #11.

The forecast application declares `fpl-data` as a workspace dependency using `tool.uv.sources`. This verifies that local package resolution is explicit and avoids a registry lookup for the internal package.

Do not add `apps/agent` yet. It becomes a workspace member when the agent application is introduced in its own issue. Do not create speculative analytics/domain packages.

## Compatibility and tooling

- Python remains >=3.12, with the repository's `.python-version` pin retained.
- One root `uv.lock` resolves the root project and all workspace members. It is generated and maintained by uv, not hand-edited.
- Existing runtime dependencies, optional `model`/`viz` extras, dev dependency group, Ruff rules, pytest configuration and `fpl-forecast` script remain at the root for now.
- `uv sync --all-packages --dev` installs the root project and all workspace members for local development. The existing `uv sync --dev` command remains valid for syncing the root project.
- CI verifies the lockfile with `uv lock --check`, installs all workspace members using `uv sync --all-packages --locked --dev`, checks that the forecast app can import its local `fpl-data` dependency, verifies the existing CLI, and runs formatting, lint and tests.
- CI uses read-only repository permissions; it does not modify or generate committed files.

## Migration boundary

This ADR creates package boundaries only. It does not move the existing `src/fpl_forecast` implementation, change CLI behavior, move tests, or alter the database/data paths. Those changes belong to issues #10 and #11.
