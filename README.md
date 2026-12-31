# FPL Point Forecast

Leakage-aware Fantasy Premier League player-points forecasts for the **next gameweek**, covering every player.

## Stack

- Python 3.12 and [uv](https://docs.astral.sh/uv/) for environments, dependencies and locking
- DuckDB for local analytical storage
- Official public FPL API for live player, team, gameweek and fixture data
- scikit-learn / LightGBM for modelling (optional forecast-app dependencies)

## Repository structure

This repository is a uv workspace monorepo:

- `packages/fpl-data`: shared FPL API, immutable raw snapshots, DuckDB schema, ingestion, repositories and typed data services.
- `apps/forecast`: forecasting application, CLI, and future feature engineering, training, evaluation and prediction use cases.
- `apps/agent`: LangGraph conversational FPL assistant and its CLI; it consumes `fpl-data` rather than implementing data access itself.
- Root project: retains the public `fpl-forecast` console command and legacy `fpl_forecast` import paths as compatibility shims.

The forecast and agent applications consume the shared data layer; neither duplicates API, database or ingestion logic. LangChain/LangGraph dependencies are isolated to `apps/agent` and are not included in the data or forecast packages.

See [ADR 0001](docs/architecture/0001-monorepo-layout.md), [ADR 0002](docs/architecture/0002-uv-workspace.md), [ADR 0003](docs/architecture/0003-fpl-data-extraction.md), [ADR 0004](docs/architecture/0004-forecast-app-migration.md), [ADR 0005](docs/architecture/0005-agent-app.md) and [ADR 0006](docs/architecture/0006-historical-data-acquisition.md).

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

## Historical data acquisition

The initial historical source is [Vaastav's public FPL dataset](https://github.com/vaastav/Fantasy-Premier-League). It publishes season-level player summaries and individual gameweek CSVs. The importer pins each acquisition to an upstream Git commit, retains raw CSVs and writes a SHA-256 provenance manifest. It does not normalize or load the historical data into DuckDB; those are subsequent pipeline stages.

List the seasons and file coverage currently published by the source:

```bash
uv run fpl-forecast historical list-seasons
```

Import only the seasons you explicitly select (repeat `--season` to select more than one):

```bash
uv run fpl-forecast historical import --season 2023-24
uv run fpl-forecast historical import --season 2022-23 --season 2023-24
```

Raw snapshots are stored under `data/raw/historical/vaastav-fpl/{season}/{upstream_commit_sha}/`. Re-running an import against the same upstream commit verifies and reuses identical files; it never overwrites a raw file. A later upstream commit creates a new snapshot.

See [historical source coverage, update cadence, licensing caveats and known limitations](docs/data/historical-sources.md) before using or redistributing the data. In particular, the upstream README warns that `xP` may be post-match and leak future information into same-gameweek predictions. Keep it out of unshifted pre-deadline features.

### Validate an imported season

After loading fixture-grain statistics, run validation against the same immutable snapshot and database:

```bash
uv run fpl-forecast historical validate --season 2023-24 --snapshot-dir data/raw/historical/vaastav-fpl/2023-24/<upstream-commit-sha> --db-path data/fpl.duckdb
```

The validator verifies source-file hashes, reconciles per-gameweek source and imported row counts, checks required normalized tables, columns and types, detects duplicate keys and broken references, checks fixture/gameweek consistency and broad numeric ranges, and reports optional-stat missingness. Structural problems fail the command (exit code 1); optional-stat missingness is reported as a warning because coverage varies by season. See [historical data quality checks](docs/data/historical-quality.md).

### Build the historical training dataset

After importing and loading completed historical seasons, create player-gameweek training examples with point-in-time performance features and chronological splits:

```bash
uv run fpl-forecast historical build-dataset --db-path data/fpl.duckdb
```

The command writes `historical_training_dataset` to DuckDB. Its cutoff is explicitly marked as an estimate because the historical source has no official deadline timestamps or timestamped player snapshots. See [training dataset rules and limitations](docs/data/training-dataset.md).

## Data access

The `fpl_data.FPLDataService` facade exposes typed methods for players, teams, gameweeks, fixtures and player-fixture statistics. It accepts a configurable DuckDB path and defaults to `data/fpl.duckdb`:

To use MotherDuck for the online service, set `FPL_DB_BACKEND=motherduck`,
`FPL_MOTHERDUCK_DATABASE` and the secret `MOTHERDUCK_TOKEN`. Local DuckDB
remains the default, and explicit non-default database paths continue to use
local files. See [MotherDuck backend setup, integration tests and operational
guardrails](docs/data/motherduck.md).

```python
from fpl_data import FPLDataService

data = FPLDataService()
players = data.players()
next_player = data.player(1)
fixtures = data.fixtures(gameweek_id=1)
```

Use `FPLRepository` directly when repository-level access is preferred. The historical fact table is player-fixture grain so double gameweeks remain distinct. The `historical_player_gameweek_stats` view provides summed player-gameweek outcomes and fixture counts without collapsing the underlying facts. Blank gameweeks are registered from header-only gameweek files but are materialized as zero-fixture player-gameweek targets only in the later training-dataset layer (#7). See [historical scheduling semantics](docs/data/historical-scheduling.md).

## CLI

The CLI implementation lives in `apps/forecast/src/fpl_forecast_app/cli.py` and uses `fpl-data` directly.

| Command | Purpose |
| --- | --- |
| `uv run fpl-forecast status` | Show project/database target |
| `uv run fpl-forecast init-db` | Create the DuckDB schema |
| `uv run fpl-forecast ingest` | Fetch and store current FPL reference data |
| `uv run fpl-forecast historical list-seasons` | List upstream historical seasons and coverage |
| `uv run fpl-forecast historical import --season 2023-24` | Acquire a selected historical season |
| `uv run fpl-forecast historical validate --season 2023-24 --snapshot-dir ...` | Validate a loaded season |
| `uv run fpl-forecast historical build-dataset` | Build leakage-aware historical training examples |

The root `fpl-forecast` console command remains available and delegates to the app CLI. Existing imports from `fpl_forecast.cli`, `fpl_forecast.api`, `fpl_forecast.db` and `fpl_forecast.ingestion` remain compatible. The API, database and ingestion implementations live in `fpl_data`.

## Data design

- **Raw:** timestamped JSON snapshots for live FPL data; commit-pinned CSV snapshots for historical source data
- **Silver:** DuckDB dimensions and fixture-level facts
- **Audit:** `ingestion_log` records live endpoint, collection timestamp, hash, row count and snapshot path; historical manifests record source commit and per-file hashes
- **Snapshots:** player payloads are timestamped so current availability and price are not mistaken for historical facts

Forecast features for gameweek N must only use information available before its deadline; current availability and price must never be backfilled into old feature rows.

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

Run `uv sync --all-packages --dev` from the repository root to install the root project and all workspace members. CI resolves the uv workspace lockfile, installs all members in locked mode, checks workspace package resolution and CLI compatibility, then runs formatting, linting and tests. Data files, local databases and trained models are excluded from Git.

## Conversational agent

The LangGraph assistant lives in `apps/agent` and exposes typed tools over the shared `FPLDataService`.

Run the deterministic demo without model credentials or network access:

```bash
uv run --package fpl-agent-app fpl-agent chat --demo --thread-id default
```

For a hosted OpenAI model, set `OPENAI_API_KEY` and configure the provider/model through environment variables:

```bash
export OPENAI_API_KEY="your-key"
export FPL_AGENT_PROVIDER=openai
export FPL_AGENT_MODEL=gpt-4o-mini
uv run --package fpl-agent-app fpl-agent chat --thread-id default
```

For a local Ollama model, install the optional integration and configure its model:

```bash
uv sync --package fpl-agent-app --extra local
export FPL_AGENT_PROVIDER=ollama
export FPL_AGENT_MODEL=llama3.2
uv run --package fpl-agent-app fpl-agent chat --thread-id default
```

The agent uses `FPL_DB_PATH` (default `data/fpl.duckdb`) for analytical FPL data and `FPL_AGENT_CHECKPOINT_PATH` (default `data/agent-checkpoints.sqlite`) for conversation state. The latter is a separate SQLite database; set it to persistent VM storage when deploying. Reuse the same `--thread-id` to resume a conversation after restarting the process. See [conversation persistence, backup and evaluation](docs/agent-memory-evaluation.md).

A small deterministic evaluation set checks tool selection separately from lexical answer-grounding regressions. Optional LangSmith tracing can be enabled with `LANGSMITH_TRACING=true` and a secret-managed `LANGSMITH_API_KEY`; neither LangSmith nor Redis is required.


## Web UI

The browser UI lives in `apps/web` (React + TypeScript + Vite) and is designed to deploy independently to Vercel. It communicates with the FastAPI/LangGraph backend through the HTTP contract documented in [apps/web/README.md](apps/web/README.md). The UI scaffold is separate from the Python `uv` workspace.

For local development: `cd apps/web && npm install && npm run dev`.

For Vercel, import this repository, set the Root Directory to `apps/web`, use the Vite preset, build command `npm run build`, and output directory `dist`. Set `VITE_AGENT_API_BASE_URL` to the backend HTTPS origin. Vite variables are public browser configuration; never put secrets in them. Backend endpoint implementation, authentication and production CORS remain follow-up work.
