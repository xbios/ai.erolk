"""Olay görevi testleri: servis düşünce otomatik görev, kesinti yorumu ve proje ayarı."""

from datetime import timedelta

import pytest

from app.services.incidents import format_duration
from tests.test_monitoring import _FakeResponse, fake_http  # noqa: F401 (fixture)


def _create_service(client, headers, project_id: int, name: str = "Ödeme API") -> int:
    response = client.post(
        f"/api/projects/{project_id}/services",
        json={"name": name, "url": "https://example.com/health"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _check(client, headers, service_id: int, monkeypatch, status_code: int, times: int = 1):
    monkeypatch.setattr(_FakeResponse, "status_code", status_code)
    for _ in range(times):
        response = client.post(f"/api/services/{service_id}/check", headers=headers)
        assert response.status_code == 200, response.text


def _incidents(client, headers, project_id: int) -> list[dict]:
    tasks = client.get(f"/api/projects/{project_id}/tasks", headers=headers).json()["items"]
    return [task for task in tasks if task["incident_service"] is not None]


def _service(client, headers, project_id: int, service_id: int) -> dict:
    services = client.get(f"/api/projects/{project_id}/services", headers=headers).json()
    return next(service for service in services if service["id"] == service_id)


def _comments(client, headers, task_id: int) -> list[str]:
    response = client.get(f"/api/tasks/{task_id}/comments", headers=headers)
    assert response.status_code == 200, response.text
    return [comment["body"] for comment in response.json()]


def _notifications(client, headers) -> list[dict]:
    return client.get("/api/notifications", headers=headers).json()["items"]


def test_incident_task_lifecycle(client, auth, project, fake_http, monkeypatch):  # noqa: F811
    headers, _ = auth
    project_id = project["id"]
    assert project["incident_tasks_enabled"] is True
    service_id = _create_service(client, headers, project_id)

    # Tek başarısızlık alarm eşiğinin altında: görev yok, kesinti başlangıcı kayıtlı.
    _check(client, headers, service_id, monkeypatch, 503)
    assert _incidents(client, headers, project_id) == []
    assert _service(client, headers, project_id, service_id)["down_since"] is not None

    # Eşik aşılınca tek bir urgent olay görevi açılır, bildirim ona bağlanır.
    _check(client, headers, service_id, monkeypatch, 503, times=2)
    incidents = _incidents(client, headers, project_id)
    assert len(incidents) == 1
    incident = incidents[0]
    assert incident["priority"] == "urgent"
    assert incident["status"] == "todo"
    assert incident["incident_service"] == {"id": service_id, "name": "Ödeme API"}
    assert "Ödeme API" in incident["title"]
    assert "https://example.com/health" in incident["description"]
    assert incident["number"] >= 1
    down = [item for item in _notifications(client, headers) if item["type"] == "service_down"]
    assert [item["task_id"] for item in down] == [incident["id"]]

    service = _service(client, headers, project_id, service_id)
    assert service["open_incident"]["id"] == incident["id"]

    activity = client.get(f"/api/projects/{project_id}/activity", headers=headers).json()["items"]
    assert any(item["action"] == "incident.opened" for item in activity)

    # Düzelince kesinti süresi yorum olarak düşer; görev açık kalır.
    _check(client, headers, service_id, monkeypatch, 200)
    comments = _comments(client, headers, incident["id"])
    assert len(comments) == 1
    assert comments[0].startswith("İzleme: servis yeniden yanıt veriyor. Kesinti süresi:")
    service = _service(client, headers, project_id, service_id)
    assert service["down_since"] is None
    assert service["open_incident"]["id"] == incident["id"]
    recovered = _notifications(client, headers)[0]
    assert recovered["type"] == "service_recovered"
    assert recovered["task_id"] == incident["id"]

    # Açık olay varken servis yine düşerse yeni görev açılmaz, mevcut göreve yazılır.
    _check(client, headers, service_id, monkeypatch, 503, times=2)
    assert [task["id"] for task in _incidents(client, headers, project_id)] == [incident["id"]]
    comments = _comments(client, headers, incident["id"])
    assert any(body.startswith("İzleme: servis yine yanıt vermiyor") for body in comments)
    assert _notifications(client, headers)[0]["task_id"] == incident["id"]

    # Olay kapatıldıktan sonraki kesinti yeni bir görev açar.
    _check(client, headers, service_id, monkeypatch, 200)
    moved = client.patch(
        f"/api/tasks/{incident['id']}/move",
        json={"status": "done", "position": 0},
        headers=headers,
    )
    assert moved.status_code == 200, moved.text
    assert _service(client, headers, project_id, service_id)["open_incident"] is None
    _check(client, headers, service_id, monkeypatch, 503, times=2)
    incidents = _incidents(client, headers, project_id)
    assert len(incidents) == 2
    assert {task["id"] for task in incidents} - {incident["id"]}


def test_incident_tasks_can_be_disabled(client, auth, project, fake_http, monkeypatch):  # noqa: F811
    headers, _ = auth
    project_id = project["id"]
    updated = client.patch(
        f"/api/projects/{project_id}", json={"incident_tasks_enabled": False}, headers=headers
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["incident_tasks_enabled"] is False

    service_id = _create_service(client, headers, project_id)
    _check(client, headers, service_id, monkeypatch, 503, times=2)

    assert _incidents(client, headers, project_id) == []
    down = [item for item in _notifications(client, headers) if item["type"] == "service_down"]
    assert len(down) == 1
    assert down[0]["task_id"] is None


def test_deleting_service_keeps_incident_task(client, auth, project, fake_http, monkeypatch):  # noqa: F811
    headers, _ = auth
    project_id = project["id"]
    service_id = _create_service(client, headers, project_id)
    _check(client, headers, service_id, monkeypatch, 503, times=2)
    [incident] = _incidents(client, headers, project_id)

    deleted = client.delete(f"/api/services/{service_id}", headers=headers)
    assert deleted.status_code == 204

    task = client.get(f"/api/tasks/{incident['id']}", headers=headers)
    assert task.status_code == 200
    assert task.json()["incident_service"] is None


def test_deleting_incident_task_keeps_service_notifications(
    client,
    auth,
    project,
    fake_http,  # noqa: F811
    monkeypatch,
):
    headers, _ = auth
    project_id = project["id"]
    service_id = _create_service(client, headers, project_id)
    _check(client, headers, service_id, monkeypatch, 503, times=2)
    [incident] = _incidents(client, headers, project_id)

    deleted = client.delete(f"/api/tasks/{incident['id']}", headers=headers)
    assert deleted.status_code == 204

    down = [item for item in _notifications(client, headers) if item["type"] == "service_down"]
    assert len(down) == 1
    assert down[0]["task_id"] is None
    assert _service(client, headers, project_id, service_id)["open_incident"] is None


def test_member_cannot_disable_incident_tasks(client, auth, project):
    from tests.conftest import register_user

    headers, _ = auth
    member_headers, member = register_user(client)
    added = client.post(
        f"/api/projects/{project['id']}/members",
        json={"email": member["email"], "role": "member"},
        headers=headers,
    )
    assert added.status_code in {200, 201}, added.text
    response = client.patch(
        f"/api/projects/{project['id']}",
        json={"incident_tasks_enabled": False},
        headers=member_headers,
    )
    assert response.status_code == 403


@pytest.mark.parametrize(
    ("delta", "expected"),
    [
        (timedelta(seconds=42), "42 sn"),
        (timedelta(minutes=3, seconds=59), "3 dk"),
        (timedelta(hours=1), "1 sa"),
        (timedelta(hours=1, minutes=5), "1 sa 5 dk"),
        (timedelta(days=2, minutes=7), "2 gün 7 dk"),
        (timedelta(seconds=-5), "0 sn"),
    ],
)
def test_format_duration(delta, expected):
    assert format_duration(delta) == expected
