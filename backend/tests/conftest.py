import os
import tempfile
from pathlib import Path

import pytest

test_dir = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "sqlite:///" + str(Path(test_dir.name) / "test.db"))
os.environ["AI_MODE"] = "mock"
os.environ["IP_DAILY_LIMIT"] = "10000"
os.environ["GLOBAL_DAILY_LIMIT"] = "10000"

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture(scope="session")
def api():
    command.upgrade(Config("alembic.ini"), "head")
    with TestClient(app) as client:
        yield client
