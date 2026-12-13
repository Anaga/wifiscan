import os
import uuid
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SAMPLES_DIR = REPO_ROOT / "samples"
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()


def pytest_collection_modifyitems(config, items):
    if DATABASE_URL:
        return
    skip = pytest.mark.skip(reason="integration test: set DATABASE_URL to run it")
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def conn():
    """A connection to DATABASE_URL, working in a fresh schema that is dropped afterwards."""
    from ingest import db

    schema = f"test_{uuid.uuid4().hex[:12]}"
    connection = db.connect(DATABASE_URL)
    connection.execute(f"CREATE SCHEMA {schema}")
    connection.execute(f"SET search_path TO {schema}")
    connection.commit()
    try:
        yield connection
    finally:
        connection.rollback()
        connection.execute(f"DROP SCHEMA {schema} CASCADE")
        connection.commit()
        connection.close()
