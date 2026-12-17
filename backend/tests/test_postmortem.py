"""Postmortem notu testleri: olay görevinden taslak, kesinti hesabı, tekillik ve silme."""

from tests.conftest import register_user
from tests.test_incidents import _check, _create_service, _incidents
from tests.test_monitoring import fake_http  # noqa: F401 (fixture)


def _open_incident(client, headers, project_id, monkeypatch) -> tuple[int, dict]:
    service_id = _create_service(client, headers, project_id)
    _check(client, headers, service_id, monkeypatch, 503, times=2)
    [incident] = _incidents(client, headers, project_id)
    return service_id, incident


def _close(client, headers, task_id: int) -> None:
    moved = client.patch(
        f"/api/tasks/{task_id}/move", json={"status": "done", "position": 0}, headers=headers
    )
    assert moved.status_code == 200, moved.text


def test_postmortem_draft_from_closed_incident(client, auth, project, fake_http, monkeypatch):  # noqa: F811
    headers, _ = auth
    project_id = project["id"]
    service_id, incident = _open_incident(client, headers, project_id, monkeypatch)
    _check(client, headers, service_id, monkeypatch, 200)
    # Aynı olay içinde ikinci kesinti (açık olay varken yeni görev açılmaz).
    _check(client, headers, service_id, monkeypatch, 503, times=2)
    _check(client, headers, service_id, monkeypatch, 200)
    _close(client, headers, incident["id"])

    response = client.post(f"/api/tasks/{incident['id']}/postmortem", headers=headers)
    assert response.status_code == 201, response.text
    note = response.json()
    code = f"{project['key']}-{incident['number']}"
    assert note["title"] == f"Postmortem: {code} Ödeme API"
    assert note["incident_task"]["id"] == incident["id"]
    body = note["body"]
    for section in ("## Özet", "## Zaman çizelgesi (UTC)", "## Etki", "## Kök neden"):
        assert section in body
    assert "## Aksiyonlar" in body
    assert f"Olay görevi açıldı ({code})" in body
    assert body.count("Servis yanıt vermedi") == 2
    assert body.count("Servis yeniden yanıt verdi (kesinti") == 2
    assert "Olay görevi kapatıldı" in body
    assert "Kesinti sayısı: 2" in body
    assert "kesinti sürüyor" not in body
    assert "https://example.com/health" in body

    task = client.get(f"/api/tasks/{incident['id']}", headers=headers).json()
    assert task["postmortem_note_id"] == note["id"]
    notes = client.get(f"/api/projects/{project_id}/notes", headers=headers).json()
    assert [item["incident_task"]["id"] for item in notes if item["id"] == note["id"]] == [
        incident["id"]
    ]
    activity = client.get(f"/api/projects/{project_id}/activity", headers=headers).json()["items"]
    assert any(item["action"] == "postmortem.created" for item in activity)

    duplicate = client.post(f"/api/tasks/{incident['id']}/postmortem", headers=headers)
    assert duplicate.status_code == 409


def test_postmortem_for_ongoing_incident(client, auth, project, fake_http, monkeypatch):  # noqa: F811
    headers, _ = auth
    _, incident = _open_incident(client, headers, project["id"], monkeypatch)

    response = client.post(f"/api/tasks/{incident['id']}/postmortem", headers=headers)
    assert response.status_code == 201, response.text
    body = response.json()["body"]
    assert "Kesinti sayısı: 1" in body
    assert "(kesinti sürüyor)" in body
    assert "Olay görevi kapatıldı" not in body


def test_postmortem_requires_member_role(client, auth, project, fake_http, monkeypatch):  # noqa: F811
    headers, _ = auth
    _, incident = _open_incident(client, headers, project["id"], monkeypatch)
    viewer_headers, viewer = register_user(client)
    added = client.post(
        f"/api/projects/{project['id']}/members",
        json={"email": viewer["email"], "role": "viewer"},
        headers=headers,
    )
    assert added.status_code in {200, 201}, added.text

    response = client.post(f"/api/tasks/{incident['id']}/postmortem", headers=viewer_headers)
    assert response.status_code == 403


def test_postmortem_survives_task_and_project_deletion(
    client,
    auth,
    project,
    fake_http,  # noqa: F811
    monkeypatch,
):
    headers, _ = auth
    project_id = project["id"]
    _, incident = _open_incident(client, headers, project_id, monkeypatch)
    note = client.post(f"/api/tasks/{incident['id']}/postmortem", headers=headers).json()

    assert client.delete(f"/api/tasks/{incident['id']}", headers=headers).status_code == 204
    notes = client.get(f"/api/projects/{project_id}/notes", headers=headers).json()
    [kept] = [item for item in notes if item["id"] == note["id"]]
    assert kept["incident_task"] is None

    # Görev bağlı postmortem'i olan proje de silinebilir (FK sırası).
    _, second = _open_incident(client, headers, project_id, monkeypatch)
    created = client.post(f"/api/tasks/{second['id']}/postmortem", headers=headers)
    assert created.status_code == 201, created.text
    assert client.delete(f"/api/projects/{project_id}", headers=headers).status_code == 204
