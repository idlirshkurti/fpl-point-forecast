# FPL Point Forecast

Leakage-aware Fantasy Premier League player-points forecasts for the **next gameweek**, covering every player.

## Stack

- Python 3.12 and [uv](https://docs.astral.sh/uv/) for environments, dependencies and locking
- DuckDB for local analytical storage
- Official public FPL API for live player, team, gameweek and fixture data
- scikit-learn / LightGBM for later modelling (optional dependencies)

## Quick start

Install Python 3.12, then:

```bash
uv sync --dev
uv run fpl-forecast status
uv run pytest
```

Initialize the local database and ingest current reference data:

```bash
uv run fpl-forecast init-db
uv run fpl-forecast ingest
```

The first ingestion downloads `bootstrap-static/` and `fixtures/`, stores immutable JSON snapshots under `data/raw/fpl/`, and upserts current players, teams, gameweeks and fixtures into `data/fpl.duckdb`.

## Data design

- **Raw:** timestamped JSON snapshots, retained before transformation
- **Silver:** DuckDB dimensions and fixture-level facts
- **Audit:** `ingestion_log` records endpoint, collection timestamp, hash, row count and snapshot path
- **Snapshots:** player payloads are timestamped so current availability and prices are not mistaken for historical facts

Player match outcomes are stored at player-fixture grain. This is necessary to represent double gameweeks correctly. Forecast features for gameweek N must only use information available before its deadline; current availability and price must never be backfilled into old feature rows.

## CLI

| Command | Purpose |
| --- | --- |
| `uv run fpl-forecast status` | Show project/database target |
| `uv run fpl-forecast init-db` | Create the DuckDB schema |
| `uv run fpl-forecast ingest` | Fetch and store current FPL reference data |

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

The GitHub Actions workflow runs formatting, linting and tests on pushes and pull requests. Data files, local databases and trained models are excluded from Git.
