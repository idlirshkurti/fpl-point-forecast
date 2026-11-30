from fpl_forecast.db import initialize_database

def test_initialize_database(tmp_path):
    path = tmp_path / "test.duckdb"
    initialize_database(path)
    assert path.exists()
