"""Test ortamı: ayrı SQLite dosyası, seed, izleme döngüsü ve Telegram botu kapalı."""

import os
from pathlib import Path
from uuid import uuid4

_TEST_DIR = Path(__file__).resolve().parent.parent / ".test-artifacts"
_TEST_DIR.mkdir(parents=True, exist_ok=True)
for stale in _TEST_DIR.glob("test.db*"):
    stale.unlink(missing_ok=True)
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_DIR / 'test.db').as_posix()}"
os.environ["SEED_DEMO_DATA"] = "false"
os.environ["MONITORING_ENABLED"] = "false"
# .env icindeki gercek token testlerde botu baslatmasin.
os.environ["TELEGRAM_BOT_TOKEN"] = ""
os.environ["SECRET_KEY"] = "test-secret-key-that-is-long-enough-for-hs256"
os.environ["ENVIRONMENT"] = "test"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client() -> TestClient:
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


def register_user(client: TestClient, email: str | None = None, full_name: str = "Test Kullanıcı"):
    email = email or f"user-{uuid4().hex[:10]}@test.dev"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "test1234", "full_name": full_name},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    headers = {"Authorization": f"Bearer {payload['access_token']}"}
    return headers, payload["user"]


@pytest.fixture
def auth(client: TestClient):
    return register_user(client, full_name="Proje Sahibi")


@pytest.fixture
def project(client: TestClient, auth):
    headers, _ = auth
    key = f"T{uuid4().hex[:5].upper()}"
    response = client.post(
        "/api/projects",
        json={"key": key, "name": "Test Projesi", "description": "Test amaçlı proje"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()
