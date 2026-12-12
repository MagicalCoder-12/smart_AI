"""Isolated test environment: temporary SQLite DB, local extraction only."""
from __future__ import annotations

import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / ".test_data"
DATA.mkdir(exist_ok=True)

os.environ["DATA_DIR"] = str(DATA)
os.environ["DATABASE_PATH"] = str(DATA / "test.db")
os.environ["EXTRACTION_MODE"] = "local"
os.environ["HIGH_VALUE_THRESHOLD"] = "5000"

Path(os.environ["DATABASE_PATH"]).unlink(missing_ok=True)

from app import config, db  # noqa: E402

# Tests must never use the developer's real AI key from .env.
config.AI_API_KEY = ""
config.EXTRACTION_MODE = "local"
config.AI_ONLY_WHEN_UNCERTAIN = False
db.init_db()

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    for table in ("events", "invoices", "known_paid"):
        with db.connect() as conn:
            conn.execute(f"DELETE FROM {table}")
    yield
