"""Checklist ve zaman kaydı testleri."""

from tests.conftest import register_user


def _create_task(client, headers, project_id: int, title: str = "Takip görevi") -> dict:
    response = client.post(
        f"/api/projects/{project_id}/tasks", json={"title": title}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


def _add_member(client, project_id: int, headers, user: dict, role: str) -> None:
    response = client.post(
        f"/api/projects/{project_id}/members",
        json={"email": user["email"], "role": role},
        headers=headers,
    )
    assert response.status_code == 201, response.text


def test_checklist_crud_and_permissions(client, auth, project):
    headers, _ = auth
    task = _create_task(client, headers, project["id"])

    created = client.post(
        f"/api/tasks/{task['id']}/checklist",
        json={"title": "Kabul kriteri 1"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    assert [item["title"] for item in created.json()["checklist"]] == ["Kabul kriteri 1"]
    assert created.json()["checklist"][0]["is_done"] is False

    item = created.json()["checklist"][0]
    toggled = client.patch(
        f"/api/tasks/{task['id']}/checklist/{item['id']}",
        json={"is_done": True},
        headers=headers,
    )
    assert toggled.status_code == 200
    assert toggled.json()["checklist"][0]["is_done"] is True

    renamed = client.patch(
        f"/api/tasks/{task['id']}/checklist/{item['id']}",
        json={"title": "Kabul kriteri (güncel)"},
        headers=headers,
    )
    assert renamed.json()["checklist"][0]["title"] == "Kabul kriteri (güncel)"

    second = client.post(
        f"/api/tasks/{task['id']}/checklist",
        json={"title": "İkinci madde"},
        headers=headers,
    ).json()
    assert len(second["checklist"]) == 2

    deleted = client.delete(f"/api/tasks/{task['id']}/checklist/{item['id']}", headers=headers)
    assert deleted.status_code == 200
    assert [entry["title"] for entry in deleted.json()["checklist"]] == ["İkinci madde"]

    # Başka görevin maddesi bu görev üzerinden güncellenemez.
    other = _create_task(client, headers, project["id"], "Diğer görev")
    foreign = client.post(
        f"/api/tasks/{other['id']}/checklist", json={"title": "Yabancı"}, headers=headers
    ).json()["checklist"][0]
    assert (
        client.patch(
            f"/api/tasks/{task['id']}/checklist/{foreign['id']}",
            json={"is_done": True},
            headers=headers,
        ).status_code
        == 404
    )

    viewer_headers, viewer = register_user(client, full_name="İzleyici")
    _add_member(client, project["id"], headers, viewer, "viewer")
    denied = client.post(
        f"/api/tasks/{task['id']}/checklist",
        json={"title": "Yetkisiz"},
        headers=viewer_headers,
    )
    assert denied.status_code == 403

    stranger_headers, _ = register_user(client)
    assert client.get(f"/api/tasks/{task['id']}", headers=stranger_headers).status_code == 404


def test_time_entries_totals_and_delete_permissions(client, auth, project):
    headers, _ = auth
    task = _create_task(client, headers, project["id"], "Süre takip görevi")

    first = client.post(
        f"/api/tasks/{task['id']}/time",
        json={"hours": 1.5, "note": "Analiz", "spent_on": "2026-11-01"},
        headers=headers,
    )
    assert first.status_code == 201, first.text
    assert first.json()["user"]["email"]

    client.post(
        f"/api/tasks/{task['id']}/time",
        json={"hours": 2.5, "note": "Uygulama"},
        headers=headers,
    )

    detail = client.get(f"/api/tasks/{task['id']}", headers=headers).json()
    assert detail["logged_hours"] == 4.0
    assert detail["estimate_hours"] is None

    entries = client.get(f"/api/tasks/{task['id']}/time", headers=headers).json()
    assert len(entries) == 2
    assert {entry["hours"] for entry in entries} == {1.5, 2.5}

    assert (
        client.post(f"/api/tasks/{task['id']}/time", json={"hours": 0}, headers=headers).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/tasks/{task['id']}/time", json={"hours": 25}, headers=headers
        ).status_code
        == 422
    )

    peer_headers, peer = register_user(client, full_name="Diğer Üye")
    admin_headers, admin = register_user(client, full_name="Yönetici")
    _add_member(client, project["id"], headers, peer, "member")
    _add_member(client, project["id"], headers, admin, "admin")

    # Başka üyenin kaydını yalnızca yönetici silebilir.
    denied = client.delete(
        f"/api/tasks/{task['id']}/time/{first.json()['id']}", headers=peer_headers
    )
    assert denied.status_code == 403

    deleted = client.delete(
        f"/api/tasks/{task['id']}/time/{first.json()['id']}", headers=admin_headers
    )
    assert deleted.status_code == 204

    remaining = client.get(f"/api/tasks/{task['id']}/time", headers=admin_headers).json()
    assert [entry["hours"] for entry in remaining] == [2.5]
    assert client.get(f"/api/tasks/{task['id']}", headers=headers).json()["logged_hours"] == 2.5


def test_task_delete_cleans_tracking_rows(client, auth, project):
    headers, _ = auth
    task = _create_task(client, headers, project["id"], "Silinecek takip görevi")
    client.post(f"/api/tasks/{task['id']}/checklist", json={"title": "Madde"}, headers=headers)
    client.post(f"/api/tasks/{task['id']}/time", json={"hours": 1.0}, headers=headers)

    assert client.delete(f"/api/tasks/{task['id']}", headers=headers).status_code == 204
    assert client.get(f"/api/tasks/{task['id']}", headers=headers).status_code == 404
