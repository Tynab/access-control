"""Point the app at a throwaway SQLite database and a fixed signing key before it is imported."""

import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="access-control-tests-"))
# CI also runs the suite against PostgreSQL by setting TEST_DATABASE_URL.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_TMP / 'test.db'}"
os.environ["JWT_SECRET"] = "test-secret-" + "x" * 40
os.environ.pop("DATASET_DIR", None)
os.environ["DEMO_LOGIN_ENABLED"] = "true"
os.environ["SHOW_DENIED_DOCUMENTS"] = "true"
# Never pick up a local data/chunks.jsonl from a developer's ingest run.
os.environ["CHUNKS_PATH"] = str(_TMP / "no-chunks.jsonl")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def login(client):
    def _login(user_id: str) -> dict:
        response = client.post("/auth/demo-login", json={"user_id": user_id})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['token']}"}

    return _login
