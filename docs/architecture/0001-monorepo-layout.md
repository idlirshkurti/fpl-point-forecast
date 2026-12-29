# ADR 0001: Monorepo layout and migration boundaries

- **Status:** Accepted for implementation planning
- **Date:** 2026-12-29
- **Issue:** [#8 — Define the monorepo layout and migration boundaries](https://github.com/idlirshkurti/fpl-point-forecast/issues/8)
- **Decision scope:** Repository structure and migration boundaries only. This ADR does not move application code.

## Context

The repository currently contains a small, working Python 3.12 application. It already has an official FPL API client, raw JSON snapshots, a DuckDB schema, an ingestion pipeline, a Typer CLI, tests and a GitHub Actions workflow. The next planned capabilities are a fuller forecasting application and a conversational FPL agent.

Both applications need the same FPL source access, ingestion, storage and deterministic data services. Duplicating those concerns would create competing implementations and inconsistent data. Separate repositories or independently deployed services are not justified yet.

The existing forecasting data work is tracked separately in issues #2–#7. This architecture must not replace or duplicate those requirements.

## Decision

Keep the existing repository and evolve it incrementally into a **uv workspace monorepo**. The forecast application and agent will be separate applications, backed by one reusable FPL data package.

Start with only the shared data package. Add other shared packages only when concrete reusable code exists; do not create speculative abstractions.

### Target layout

```text
fpl-point-forecast/
├── apps/
│   ├── forecast/                 # Forecasting use cases, features, training and evaluation
│   └── agent/                    # LangGraph conversational interface and orchestration
├── packages/
│   └── fpl-data/                 # FPL API, ingestion, storage and typed data access
├── data/                         # Local DuckDB and raw/processed data; never committed
├── docs/
│   └── architecture/             # ADRs and architecture documentation
├── tests/                        # Cross-package integration tests, where needed
├── .github/workflows/            # CI
├── pyproject.toml                # uv workspace/root configuration
├── uv.lock
└── README.md
```

Future additions, only when justified:

- `packages/fpl-analytics/`: deterministic calculations or reports demonstrably reused by both applications.
- A separate domain package: only if shared domain logic becomes substantial enough to warrant its own package. Do not introduce it as a placeholder.

### Ownership boundaries

| Area | Owns | Must not own |
| --- | --- | --- |
| `packages/fpl-data` | Official FPL API client; source adapters; raw snapshots; ingestion; DuckDB/Parquet persistence; database schema and migrations; repositories; typed data-access services | Forecast model training; LangGraph orchestration; prompts; user-facing agent behaviour |
| `apps/forecast` | Forecast-specific feature definitions and pipelines; leakage-safe training datasets; baselines and models; backtesting; prediction output; forecasting CLI/use cases | Its own copy of the FPL API client, ingestion pipeline or shared database implementation |
| `apps/agent` | LangGraph graph/state; prompts; tool definitions and routing; conversational interface; thread checkpoint integration | Ad-hoc SQL, duplicate ingestion, or independent implementations of FPL calculations |
| `packages/fpl-analytics` (future) | Only concrete deterministic analytics shared by forecast and agent | App-specific orchestration or model training |
| Root/docs/CI | Workspace configuration, developer commands, repository-wide checks, architecture decisions | Business logic |

The data package is the single source of truth for FPL acquisition and persistence. Both apps consume it through typed Python interfaces. The agent calls deterministic services exposed as tools; it does not query DuckDB directly or reproduce calculations in prompts.

### Existing code inventory and destination

The current dependency direction is:

```text
fpl_forecast.cli
  ├── fpl_forecast.db
  └── fpl_forecast.ingestion.pipeline
        ├── fpl_forecast.api
        └── fpl_forecast.db

tests ──> fpl_forecast.api / db / ingestion.pipeline
```

| Current path | Current responsibility | Planned destination |
| --- | --- | --- |
| `src/fpl_forecast/api.py` | Synchronous FPL HTTP client and immutable raw snapshot writer | `packages/fpl-data/src/fpl_data/api.py` (or equivalent focused modules) |
| `src/fpl_forecast/db.py` | DuckDB connection, default path and schema initialization | `packages/fpl-data/src/fpl_data/db.py` |
| `src/fpl_forecast/ingestion/` | Current FPL reference-data ingestion and audit logging | `packages/fpl-data/src/fpl_data/ingestion/` |
| `src/fpl_forecast/cli.py` | Typer commands: `status`, `init-db`, `ingest` | Forecast app CLI/use-case layer, while preserving the public command |
| `tests/test_api.py`, `test_db.py`, `test_ingestion.py` | Tests for API, persistence and ingestion | Tests alongside `fpl-data` |
| Future model/features/training/backtesting | Forecast-specific logic | `apps/forecast/` |
| Future LangGraph graph, prompts and tools | Agent-specific logic | `apps/agent/` |
| `README.md`, `pyproject.toml`, `uv.lock`, CI | Repository-wide developer experience | Remain at repository root |

The current dependency graph is intentionally simple: `api.py` has no project-internal imports; `db.py` owns DuckDB access; ingestion depends on API and DB; the CLI composes DB and ingestion. Keep this direction during extraction. The data package must not depend on either application.

## Compatibility requirements

The existing public CLI is part of the current developer interface and must continue to work:

- `fpl-forecast status`
- `fpl-forecast init-db`
- `fpl-forecast ingest`

The command name and command semantics must remain available through the migration. If the package entry point has to move, provide a compatibility entry point or a documented, tested transition before removing the old one. Do not silently rename the command.

Preserve the current local defaults unless a deliberate, documented change is approved:

- DuckDB database: `data/fpl.duckdb`
- Raw snapshots: `data/raw/fpl/`
- Data files, local databases, environments and model artifacts remain excluded from Git.

Both apps must resolve the same configured database and data directories. Centralize path/configuration handling in the data package; do not let each app invent its own defaults. Keep local DuckDB/Parquet as the default. A future MotherDuck backend must be an explicit configuration choice, not a hard dependency.

## Workspace and dependency rules

- Use Python 3.12 and `uv`, retaining a single committed root `uv.lock`.
- Give each workspace member its own `pyproject.toml` and installable package boundary.
- Keep shared dependencies and workspace membership explicit; avoid duplicated dependency declarations where uv workspace sources can be used.
- The data package may depend on HTTP, validation and storage libraries. It must not depend on LangChain/LangGraph or forecasting model libraries.
- The forecast app may depend on `fpl-data` and model/feature libraries.
- The agent app may depend on `fpl-data` and LangGraph/LangChain integrations.
- Neither application may import implementation modules from the other application.
- Keep optional heavy model, visualization and LLM dependencies out of the shared data package and avoid installing them for unrelated workflows.

The exact workspace-root packaging and script wiring will be implemented and tested in issue #9. That issue must preserve the CLI compatibility requirements above.

## Migration sequence

1. **This issue / ADR:** document target layout, ownership, compatibility constraints, current inventory, migration and rollback. No application code moves.
2. **Issue #9 — uv workspace and CI:** configure the workspace and root tooling; keep Python 3.12, lockfile, format/lint/test commands and CI working.
3. **Issue #10 — shared data package:** extract API, DB and ingestion into `packages/fpl-data`; move or adapt their tests; retain compatibility imports/CLI wiring as needed.
4. **Issue #11 — forecast app:** move forecast-specific use cases into `apps/forecast`; make it consume `fpl-data`; verify the existing CLI still works.
5. **Later agent issues:** create `apps/agent` against the stable data services. Do not block data extraction on agent implementation.

At each step, make a small reviewable PR, run the full test suite and CI, and avoid mixing data-model changes from issues #2–#7 into structural migration PRs.

## Rollback strategy

- Each migration step is isolated in its own branch/PR and can be reverted independently.
- Do not delete the old import path or CLI entry point in the same change that introduces its replacement. Keep a compatibility shim until callers and tests have migrated.
- Before moving persisted data or changing schema/path semantics, retain the original files and provide a reversible migration or documented backup/restore procedure.
- If workspace resolution or CI fails, revert the affected migration PR; the current single-project layout remains the known-good baseline.
- Do not rewrite Git history or force-push shared branches as a rollback mechanism.

## Consequences

**Benefits:** one authoritative FPL data implementation; clear separation of application concerns; independent testing and deployment options later; incremental migration without a rewrite.

**Trade-offs:** workspace configuration and dependency boundaries add some setup complexity. Compatibility wiring may be temporary duplication, but it is preferable to breaking the existing CLI or imports during migration.

## Explicit non-goals

- Moving or rewriting application code in this issue.
- Implementing the forecasting model, historical imports or feature engineering (issues #2–#7 remain authoritative).
- Building the LangGraph agent, adding Tavily/Redis/MotherDuck, or deploying services.
- Creating speculative shared packages or microservices.
