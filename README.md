# FPL Point Forecast

Leakage-aware Fantasy Premier League player-points forecasts for the **next gameweek**, covering every player.

## Stack

- Python 3.12 and [uv](https://docs.astral.sh/uv/) for environments, dependencies and locking
- DuckDB for local analytical storage
- Official public FPL API for live player, team, gameweek and fixture data
- scikit-learn / LightGBM for later modelling (optional dependencies)

## Repository structure

This repository is a uv workspace monorepo:

- `packages/fpl-data`: shared FPL API, immutable raw snapshots, DuckDB schema, ingestion, repositories and typed data services.
- `apps/forecast`: next-gameweek forecasting application boundary.
- Root project: retains the existing `fpl-forecast` CLI and compatibility imports during the forecast application migration.

Both applications consume the same configured data layer. The package has no LangChain/LangGraph dependency; agent tools will wrap its typed service interfaces in a later issue.

See [ADR 0001](docs/architecture/0001-monorepo-layout.md), [ADR 0002](docs/architecture/0002-uv-workspace.md) and [ADR 0003](docs/architecture/0003-fpl-data-extraction.md).

## Quick start

Install Python 3.12, then:

```bash
uv sync --all-packages --dev
uv run fpl-forecast status
uv run pytest
```

Initialize the local database and ingest current reference data:

```bash
uv run fpl-forecast init-db
uv run fpl-forecast ingest
```

The first ingestion downloads `bootstrap-static/` and `fixtures/`, stores immutable JSON snapshots under `data/raw/fpl/`, and upserts current players, teams, gameweeks and fixtures into `data/fpl.duckdb`.

## Data access

The `fpl_data.FPLDataService` facade exposes typed methods for players, teams, gameweeks, fixtures and player-fixture statistics. It accepts a configurable DuckDB path and defaults to `data/fpl.duckdb`:

```python
from fpl_data import FPLDataService

data = FPLDataService()
players = data.players()
next_player = data.player(1)
fixtures = data.fixtures(gameweek_id=1)
```

Use `FPLRepository` directly when repository-level access is preferred. The historical fact table is player-fixture grain so double gameweeks remain distinct. The schema is preserved; this extraction does not introduce a database migration.

## Data design

- **Raw:** timestamped JSON snapshots, retained before transformation
- **Silver:** DuckDB dimensions and fixture-level facts
- **Audit:** `ingestion_log` records endpoint, collection timestamp, hash, row count and snapshot path
- **Snapshots:** player payloads are timestamped so current availability and price are not mistaken for historical facts

Forecast features for gameweek N must only use information available before its deadline; current availability and price must never be backfilled into old feature rows.

## CLI compatibility

| Command | Purpose |
| --- | --- |
| `uv run fpl-forecast status` | Show project/database target |
| `uv run fpl-forecast init-db` | Create the DuckDB schema |
| `uv run fpl-forecast ingest` | Fetch and store current FPL reference data |

The existing `fpl_forecast.api`, `fpl_forecast.db` and `fpl_forecast.ingestion` import paths remain as thin compatibility shims. Their implementations now live in `fpl_data`.

## Repository roadmap

1. **Foundation:** API client, raw snapshots, DuckDB schema, ingestion audit and tests.
2. **Historical dataset:** import historical FPL seasons and build player-fixture targets.
3. **Features:** leakage-safe minutes, form, opponent, fixture, team, availability and price features.
4. **Baselines:** recent-form, season-average and position-specific benchmarks.
5. **Models:** minutes and points models; compare direct expected-points regression with component approaches.
6. **Validation:** chronological walk-forward evaluation using MAE, RMSE, bias and rank metrics.
7. **Forecast output:** next-gameweek predictions for all players, including blank-gameweek players, with double-gameweek fixture expectations summed.

## Development

```bash
uv run ruff format .
uv run ruff check .
uv run pytest
```

Run `uv sync --all-packages --dev` from the repository root to install the root project and all workspace members. CI verifies the committed lockfile with `uv lock --check`, installs in locked mode, checks workspace package resolution and the existing CLI, then runs formatting, linting and tests. Data files, local databases and trained models are excluded from Git.
