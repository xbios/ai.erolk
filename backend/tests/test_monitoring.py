"""İzleme ve panel testleri (dış ağ çağrısı taklit edilir)."""

from datetime import date, timedelta

import pytest


class _FakeResponse:
    status_code = 200


class _FakeAsyncClient:
    """httpx.AsyncClient yerine geçen, her zaman 200 dönen sahte istemci."""

    def __init__(self, **kwargs):
        self.kwargs = kwargs

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def request(self, method, url):
        return _FakeResponse()


@pytest.fixture
def fake_http(monkeypatch):
    import httpx

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)
    yield


def test_service_validation_rejects_non_http_url(client, auth, project):
    headers, _ = auth
    response = client.post(
        f"/api/projects/{project['id']}/services",
        json={"name": "Geçersiz", "url": "ftp://example.com"},
        headers=headers,
    )
    assert response.status_code == 400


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

    checks = client.get(f"/api/services/{service_id}/checks", headers=headers).json()
    assert len(checks) == 1
    assert service_id in [
        item["id"] for item in client.get("/api/services", headers=headers).json()
    ]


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
