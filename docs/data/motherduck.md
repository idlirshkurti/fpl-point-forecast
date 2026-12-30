# MotherDuck backend

The shared `fpl-data` package supports local DuckDB and MotherDuck through the
same connection factory, schema and repositories. Local DuckDB remains the
default. The agent, forecast application, current-data ingestion and historical
fixture-stat loader use the same configured backend.

## Configuration

Keep these values in the runtime environment or a secret manager, never in Git:

```bash
FPL_DB_BACKEND=motherduck
FPL_MOTHERDUCK_DATABASE=fpl_platform
MOTHERDUCK_TOKEN=<secret>
```

- `FPL_DB_BACKEND`: `duckdb` (default) or `motherduck`.
- `FPL_MOTHERDUCK_DATABASE`: an existing MotherDuck database name. It is
  required when MotherDuck is selected; the connection never silently falls
  back to local storage.
- `MOTHERDUCK_TOKEN`: a MotherDuck access token. The DuckDB connection URL
  uses the token as a URL-encoded parameter. Application errors intentionally
  do not echo the connection URL or token.

When `FPL_DB_BACKEND` is unset or `duckdb`, the application uses
`FPL_DB_PATH` (default `data/fpl.duckdb`). Passing a non-default database
path directly to the Python connection factory is an explicit local DuckDB
override, which keeps existing tests and path-based workflows isolated from
cloud storage.

For the online service, set the three MotherDuck variables in the Oracle VM's
secret/environment configuration. Do not put the token in `.env.example`,
source control, command-line arguments, logs, traces or checkpoint state.

## Database setup

Create a dedicated database for this project, for example `fpl_platform`, in
the intended MotherDuck organization and region before configuring the app.
Do not reuse an unrelated database: the schema initializer creates FPL tables
and the historical aggregate view in the selected database.

MotherDuck's `CREATE DATABASE` syntax does not expose a per-database region
argument. Region selection appears to be handled at the organization/account
level, but this connection does not expose the current region. Confirm that
the connected organization is provisioned in the intended EU region (AWS
`eu-central-1`, Frankfurt) before creating the project database. The
application cannot move an existing organization or database between regions.

After the database exists, initialize its schema from an environment configured
for MotherDuck:

```bash
uv run fpl-forecast init-db
```

Then run the same ingestion commands as local DuckDB:

```bash
uv run fpl-forecast ingest
uv run fpl-forecast historical load-stats --season 2023-24 --snapshot-dir data/raw/historical/vaastav-fpl/2023-24/<upstream-commit-sha>
uv run fpl-forecast historical build-dataset
```

Raw historical CSV snapshots and manifests remain local files under
`data/raw/historical/`. They are immutable, portable source artifacts and are
not uploaded to MotherDuck by the database adapter.

## Development and CI

Normal tests and GitHub Actions do not need a MotherDuck account or token.
Tests using a custom `tmp_path` database continue to use local DuckDB even if
the MotherDuck backend is configured in the process environment.

Optional integration tests require a dedicated, pre-created test database:

```bash
export MOTHERDUCK_TOKEN=<secret>
export FPL_MOTHERDUCK_TEST_DATABASE=fpl_platform_test
uv run pytest packages/fpl-data/tests/test_motherduck_integration.py
```

The test initializes the schema and performs read-only service queries. It
does not delete or overwrite application records. Use a separate database
rather than the production FPL database.

## Cost, privacy and recovery

- Keep MotherDuck on the selected Lite allowance and disable paid overages in
  account billing settings. Monitor the current storage and compute quotas in
  the MotherDuck UI; do not treat historical published quota values as
  permanent guarantees.
- Use a dedicated least-privilege token for the application. Rotate it if it
  is exposed. Never log token-bearing connection strings.
- Keep immutable raw snapshots/manifests outside MotherDuck. Export curated
  tables to Parquet periodically if they need an independent backup or
  migration path.
- Local DuckDB remains a supported fallback: set `FPL_DB_BACKEND=duckdb`
  (or unset it) and use `FPL_DB_PATH`. The MotherDuck backend does not change
  the SQLite LangGraph checkpoint database.
- MotherDuck is the analytical database only; it does not host FastAPI,
  LangGraph or the browser UI.

## Implementation notes

The adapter deliberately reuses the DuckDB Python client and existing SQL
schema. It does not add a second ORM, change repository queries, or make
MotherDuck a requirement for installation. Database name and token are supplied
at runtime. Schema initialization remains idempotent.
