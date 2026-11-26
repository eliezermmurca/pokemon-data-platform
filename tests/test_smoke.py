def test_imports():
    import dlt  # noqa: F401
    import duckdb  # noqa: F401
    import polars  # noqa: F401
    import prefect  # noqa: F401

    import pokemon_platform

    assert pokemon_platform.__version__ == "0.1.0"
