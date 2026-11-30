# FPL Point Forecast

Leakage-aware Fantasy Premier League player-points forecasts for the **next gameweek**, covering all players.

## Stack
- Python 3.12; dependency and environment management with [uv](https://docs.astral.sh/uv/)
- DuckDB for analytical storage
- Public FPL API for live player, team, fixture, and gameweek data
- scikit-learn / LightGBM for model development (optional dependencies)

## Quick start
```bash
uv sync
uv run fpl-forecast status
uv run pytest
```

Initialize the local database:
```bash
uv run python -c "from fpl_forecast.db import initialize_database; initialize_database()"
```

## Initial architecture
- `data/raw/`: immutable raw API snapshots (excluded from git)
- DuckDB: canonical tables for players, teams, gameweeks, fixtures, fixture-grain player stats, timestamped snapshots, and ingestion audit logs
- `src/fpl_forecast/`: ingestion and forecasting code
- `tests/`: automated tests

## Forecasting guardrails
- Forecast target is next-gameweek points.
- Features for gameweek N must only use information available before its deadline.
- Store fixture-grain outcomes to handle double gameweeks.
- Preserve collection timestamps for live snapshots; don't backfill current availability/price into historical pre-deadline feature rows.
- Evaluate with chronological, walk-forward validation.

## Roadmap
1. Data foundations: API ingestion, snapshots, schema, tests.
2. Historical dataset: build fixture/gameweek target and feature rows.
3. Features: minutes, form, opponent, fixture context, team context, availability and price when timestamp-valid.
4. Baselines: mean, minutes-aware, position-specific and simple regression baselines.
5. Models: gradient boosting and calibrated expected minutes / points.
6. Validation: walk-forward evaluation, MAE, RMSE, rank metrics and calibration.
7. Forecast output: next-gameweek prediction for every player, including players expected to score zero.
