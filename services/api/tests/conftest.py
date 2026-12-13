import os
import uuid
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
# The tables are created by ingest; integration tests use its schema file.
SCHEMA_SQL = REPO_ROOT / "services" / "ingest" / "src" / "ingest" / "schema.sql"
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()


def pytest_collection_modifyitems(config, items):
    if DATABASE_URL:
        return
    skip = pytest.mark.skip(reason="integration test: set DATABASE_URL to run it")
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def test_schema():
    """A fresh schema in DATABASE_URL with the WiFiScan tables; dropped afterwards.

    Yields (connection for test data, schema name).
    """
    import psycopg

    schema = f"test_{uuid.uuid4().hex[:12]}"
    conn = psycopg.connect(DATABASE_URL, autocommit=True)
    conn.execute(f"CREATE SCHEMA {schema}")
    conn.execute(f"SET search_path TO {schema}")
    conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
    try:
        yield conn, schema
    finally:
        conn.execute(f"DROP SCHEMA {schema} CASCADE")
        conn.close()
