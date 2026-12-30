"""Backward-compatible root CLI import; implementation lives in fpl_forecast_app."""
from fpl_forecast_app.cli import app

__all__ = ["app"]


if __name__ == "__main__":
    app()
