"""İzleme ve panel testleri (dış ağ çağrısı taklit edilir)."""

from contextlib import asynccontextmanager
from datetime import date, timedelta

import pytest


class _FakeResponse:
    status_code = 200
    headers = {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class _FakeAsyncClient:
    """httpx.AsyncClient yerine geçen, her zaman 200 dönen sahte istemci."""

    requests = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    @asynccontextmanager
    async def stream(self, method, url, **kwargs):
        self.requests.append({"method": method, "url": url, "kwargs": kwargs})
        async with _FakeResponse() as response:
            yield response


@pytest.fixture
def fake_http(monkeypatch):
    import httpx

    import app.services.monitoring as monitoring

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)
    _FakeAsyncClient.requests = []

    async def resolve_public_ip(_url):
        return "93.184.216.34"

    monkeypatch.setattr(monitoring, "_resolve_public_ip", resolve_public_ip)
    yield


def test_service_validation_rejects_non_http_url(client, auth, project):
    headers, _ = auth
    response = client.post(
        f"/api/projects/{project['id']}/services",
        json={"name": "Geçersiz", "url": "ftp://example.com"},
        headers=headers,
    )
    assert response.status_code == 400
    private_ip = client.post(
        f"/api/projects/{project['id']}/services",
        json={"name": "Yerel", "url": "http://127.0.0.1/health"},
        headers=headers,
    )
    assert private_ip.status_code == 400
    credentials = client.post(
        f"/api/projects/{project['id']}/services",
        json={"name": "Kimlik bilgili", "url": "https://user:password@example.com/health"},
        headers=headers,
    )
    assert credentials.status_code == 400


def test_monitor_target_rejects_private_dns_and_ip(monkeypatch):
    import asyncio
    import socket

    import app.services.monitoring as monitoring

    def resolve_private_address(hostname, port, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", port))]

    monkeypatch.setattr(socket, "getaddrinfo", resolve_private_address)
    with pytest.raises(ValueError, match="public IP"):
        asyncio.run(monitoring._resolve_public_ip("https://example.test/health"))

    with pytest.raises(ValueError, match="public IP"):
        asyncio.run(monitoring._resolve_public_ip("http://127.0.0.1/health"))


def test_legacy_monitoring_schema_gets_alert_columns():
    from sqlalchemy import create_engine, inspect, text

    from app.db.upgrade import current_revision, head_revision, upgrade_database

    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE task (id INTEGER PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE monitoredservice (id INTEGER PRIMARY KEY)"))
        connection.execute(
            text("CREATE TABLE servicecheck (service_id INTEGER, checked_at DATETIME)")
        )
        connection.execute(text("INSERT INTO monitoredservice (id) VALUES (1)"))

    upgrade_database(engine)

    columns = {column["name"] for column in inspect(engine).get_columns("monitoredservice")}
    assert {"consecutive_failures", "alert_active"}.issubset(columns)
    indexes = {index["name"] for index in inspect(engine).get_indexes("servicecheck")}
    assert "ix_servicecheck_service_checked" in indexes
    with engine.connect() as connection:
        values = connection.execute(
            text("SELECT consecutive_failures, alert_active FROM monitoredservice WHERE id = 1")
        ).one()
        revision = current_revision(connection)
    assert values == (0, False)
    assert revision == head_revision()
    engine.dispose()


def test_service_check_updates_status(client, auth, project, fake_http):
    headers, _ = auth
    created = client.post(
        f"/api/projects/{project['id']}/services",
        json={"name": "API", "url": "https://example.com/health", "interval_seconds": 300},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    service_id = created.json()["id"]
    assert created.json()["last_status"] == "unknown"

    checked = client.post(f"/api/services/{service_id}/check", headers=headers)
    assert checked.status_code == 200
    payload = checked.json()
    assert payload["check"]["ok"] is True
    assert payload["service"]["last_status"] == "up"
    assert payload["service"]["last_status_code"] == 200
    request = _FakeAsyncClient.requests[0]
    assert request["url"].host == "93.184.216.34"
    assert request["kwargs"]["headers"]["Host"] == "example.com"
    assert request["kwargs"]["extensions"]["sni_hostname"] == b"example.com"

    checks = client.get(f"/api/services/{service_id}/checks", headers=headers).json()["items"]
    assert len(checks) == 1
    assert service_id in [
        item["id"] for item in client.get("/api/services", headers=headers).json()
    ]


def test_service_can_be_updated_and_paused(client, auth, project):
    headers, _ = auth
    created = client.post(
        f"/api/projects/{project['id']}/services",
        json={"name": "API", "url": "https://example.com/health"},
        headers=headers,
    )
    service_id = created.json()["id"]

    updated = client.patch(
        f"/api/services/{service_id}",
        json={"name": "Backend API", "interval_seconds": 900, "is_active": False},
        headers=headers,
    )

    assert updated.status_code == 200
    assert updated.json()["name"] == "Backend API"
    assert updated.json()["interval_seconds"] == 900
    assert updated.json()["is_active"] is False


def test_service_notifications_after_consecutive_failures_and_recovery(
    client, auth, project, fake_http, monkeypatch
):
    headers, _ = auth
    created = client.post(
        f"/api/projects/{project['id']}/services",
        json={"name": "API", "url": "https://example.com/health"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    service_id = created.json()["id"]
    monkeypatch.setattr(_FakeResponse, "status_code", 503)

    first_failure = client.post(f"/api/services/{service_id}/check", headers=headers)
    assert first_failure.status_code == 200
    notifications_url = "/api/notifications"
    assert client.get(notifications_url, headers=headers).json()["items"] == []

    second_failure = client.post(f"/api/services/{service_id}/check", headers=headers)
    assert second_failure.status_code == 200
    notifications = client.get(notifications_url, headers=headers).json()["items"]
    assert [item["type"] for item in notifications] == ["service_down"]

    client.post(f"/api/services/{service_id}/check", headers=headers)
    notifications = client.get(notifications_url, headers=headers).json()["items"]
    assert [item["type"] for item in notifications] == ["service_down"]

    monkeypatch.setattr(_FakeResponse, "status_code", 200)
    recovered = client.post(f"/api/services/{service_id}/check", headers=headers)
    assert recovered.status_code == 200
    notifications = client.get(notifications_url, headers=headers).json()["items"]
    assert [item["type"] for item in notifications] == ["service_recovered", "service_down"]


def test_service_history_groups_checks_by_time_bucket(
    client, auth, project, fake_http, monkeypatch
):
    headers, _ = auth
    created = client.post(
        f"/api/projects/{project['id']}/services",
        json={"name": "API", "url": "https://example.com/health"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    service_id = created.json()["id"]

    client.post(f"/api/services/{service_id}/check", headers=headers)
    monkeypatch.setattr(_FakeResponse, "status_code", 503)
    client.post(f"/api/services/{service_id}/check", headers=headers)

    history = client.get(
        f"/api/services/{service_id}/history", params={"hours": 24}, headers=headers
    )
    assert history.status_code == 200
    points = history.json()
    assert len(points) == 1
    assert points[0]["check_count"] == 2
    assert points[0]["uptime_percent"] == 50.0
    assert points[0]["average_latency_ms"] is not None


def test_service_check_blocks_private_dns_results(client, auth, project, fake_http, monkeypatch):
    import app.services.monitoring as monitoring

    headers, _ = auth
    created = client.post(
        f"/api/projects/{project['id']}/services",
        json={"name": "API", "url": "https://example.com/health"},
        headers=headers,
    )
    service_id = created.json()["id"]

    async def reject_private_ip(_url):
        raise ValueError("Monitor target must resolve only to public IP addresses")

    monkeypatch.setattr(monitoring, "_resolve_public_ip", reject_private_ip)
    checked = client.post(f"/api/services/{service_id}/check", headers=headers)

    assert checked.status_code == 200
    assert checked.json()["check"]["ok"] is False
    assert _FakeAsyncClient.requests == []


def test_service_check_revalidates_redirect_targets(client, auth, project, fake_http, monkeypatch):
    import app.services.monitoring as monitoring

    headers, _ = auth
    created = client.post(
        f"/api/projects/{project['id']}/services",
        json={"name": "API", "url": "https://example.com/health"},
        headers=headers,
    )
    service_id = created.json()["id"]
    monkeypatch.setattr(_FakeResponse, "status_code", 302)
    monkeypatch.setattr(_FakeResponse, "headers", {"location": "http://127.0.0.1/private"})

    async def resolve_redirect(url):
        if "example.com" in url:
            return "93.184.216.34"
        raise ValueError("Monitor target must resolve only to public IP addresses")

    monkeypatch.setattr(monitoring, "_resolve_public_ip", resolve_redirect)
    checked = client.post(f"/api/services/{service_id}/check", headers=headers)

    assert checked.status_code == 200
    assert checked.json()["check"]["ok"] is False
    assert len(_FakeAsyncClient.requests) == 1


def test_dashboard_overview(client, auth, project):
    headers, _ = auth
    client.post(
        f"/api/projects/{project['id']}/tasks",
        json={
            "title": "Gecikmiş görev",
            "status": "todo",
            "priority": "urgent",
            "due_date": (date.today() - timedelta(days=2)).isoformat(),
        },
        headers=headers,
    )
    client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"title": "Tamamlanan görev", "status": "done"},
        headers=headers,
    )

    response = client.get("/api/dashboard/overview", headers=headers)
    assert response.status_code == 200
    data = response.json()

    assert data["stats"]["projects"] == 1
    assert data["stats"]["total_tasks"] == 2
    assert data["stats"]["done_tasks"] == 1
    assert data["stats"]["open_tasks"] == 1
    assert data["stats"]["overdue_tasks"] == 1
    assert data["stats"]["completion_rate"] == 50.0
    assert len(data["throughput"]) == 7
    assert len(data["status_breakdown"]) == 5

    scoped = client.get(
        "/api/dashboard/overview", params={"project_id": project["id"]}, headers=headers
    )
    assert scoped.status_code == 200
    assert scoped.json()["stats"]["total_tasks"] == 2
