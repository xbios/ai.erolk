"""Yol haritası, sürüm kaydı ve görev bağımlılığı testleri."""

from tests.conftest import register_user


def _create_project(client, headers, key: str) -> dict:
    response = client.post(
        "/api/projects",
        json={"key": key, "name": "İkinci Proje"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_task(client, headers, project_id: int, title: str, **extra) -> dict:
    response = client.post(
        f"/api/projects/{project_id}/tasks",
        json={"title": title, **extra},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_milestone_crud_task_link_and_progress(client, auth, project):
    headers, _ = auth

    created = client.post(
        f"/api/projects/{project['id']}/milestones",
        json={"title": "v1.0", "description": "İlk sürüm", "due_date": "2026-12-01"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    milestone = created.json()
    assert milestone["task_count"] == 0
    assert milestone["progress"] == 0.0
    assert milestone["completed_at"] is None

    task = _create_task(
        client, headers, project["id"], "Kapsam görevi", milestone_id=milestone["id"]
    )
    assert task["milestone"]["title"] == "v1.0"

    listing = client.get(f"/api/projects/{project['id']}/milestones", headers=headers).json()
    assert listing[0]["task_count"] == 1
    assert listing[0]["done_count"] == 0

    client.patch(f"/api/tasks/{task['id']}", json={"status": "done"}, headers=headers)
    listing = client.get(f"/api/projects/{project['id']}/milestones", headers=headers).json()
    assert listing[0]["done_count"] == 1
    assert listing[0]["progress"] == 100.0

    completed = client.patch(
        f"/api/projects/{project['id']}/milestones/{milestone['id']}",
        json={"completed": True},
        headers=headers,
    )
    assert completed.status_code == 200
    assert completed.json()["completed_at"] is not None

    reopened = client.patch(
        f"/api/projects/{project['id']}/milestones/{milestone['id']}",
        json={"completed": False},
        headers=headers,
    )
    assert reopened.json()["completed_at"] is None

    # Başka projenin milestone'u göreve atanamaz.
    other = _create_project(client, headers, "OTHER1")
    foreign = client.post(
        f"/api/projects/{other['id']}/milestones",
        json={"title": "Yabancı milestone"},
        headers=headers,
    ).json()
    rejected = client.patch(
        f"/api/tasks/{task['id']}",
        json={"milestone_id": foreign["id"]},
        headers=headers,
    )
    assert rejected.status_code == 400

    removed = client.delete(
        f"/api/projects/{project['id']}/milestones/{milestone['id']}", headers=headers
    )
    assert removed.status_code == 204
    assert client.get(f"/api/tasks/{task['id']}", headers=headers).json()["milestone"] is None


def test_release_crud_and_deployed_defaults(client, auth, project):
    headers, _ = auth

    planned = client.post(
        f"/api/projects/{project['id']}/releases",
        json={"version": "v1.0.0"},
        headers=headers,
    )
    assert planned.status_code == 201, planned.text
    assert planned.json()["status"] == "planned"
    assert planned.json()["environment"] == "production"
    assert planned.json()["deployed_at"] is None

    deployed = client.post(
        f"/api/projects/{project['id']}/releases",
        json={
            "version": "v1.0.1",
            "status": "deployed",
            "environment": "staging",
            "commit_ref": "abc123",
            "notes": "Sürüm adayı",
        },
        headers=headers,
    )
    assert deployed.status_code == 201
    assert deployed.json()["deployed_at"] is not None
    assert deployed.json()["created_by"]["email"]
    assert deployed.json()["commit_ref"] == "abc123"

    listing = client.get(f"/api/projects/{project['id']}/releases", headers=headers).json()
    assert [item["version"] for item in listing] == ["v1.0.1", "v1.0.0"]

    promoted = client.patch(
        f"/api/projects/{project['id']}/releases/{planned.json()['id']}",
        json={"status": "deployed", "environment": "production"},
        headers=headers,
    )
    assert promoted.status_code == 200
    assert promoted.json()["deployed_at"] is not None

    activity = client.get(f"/api/projects/{project['id']}/activity", headers=headers).json()[
        "items"
    ]
    actions = [item["action"] for item in activity]
    assert "release.created" in actions
    assert "release.updated" in actions

    deleted = client.delete(
        f"/api/projects/{project['id']}/releases/{deployed.json()['id']}", headers=headers
    )
    assert deleted.status_code == 204
    assert len(client.get(f"/api/projects/{project['id']}/releases", headers=headers).json()) == 1


def test_task_dependencies_cycles_and_resolution(client, auth, project):
    headers, _ = auth
    first = _create_task(client, headers, project["id"], "Bağımlı görev")
    blocker = _create_task(client, headers, project["id"], "Engelleyen görev")
    third = _create_task(client, headers, project["id"], "Üçüncü görev")

    linked = client.post(
        f"/api/tasks/{first['id']}/dependencies",
        json={"blocked_by_task_id": blocker["id"]},
        headers=headers,
    )
    assert linked.status_code == 201, linked.text
    payload = linked.json()
    assert payload["is_blocked"] is True
    assert [item["id"] for item in payload["blocked_by"]] == [blocker["id"]]
    assert payload["blocked_by"][0]["number"] == blocker["number"]

    # Engel tamamlanınca görev çözülür.
    client.patch(f"/api/tasks/{blocker['id']}", json={"status": "done"}, headers=headers)
    assert client.get(f"/api/tasks/{first['id']}", headers=headers).json()["is_blocked"] is False

    # Aynı bağımlılık tekrar eklenemez.
    duplicate = client.post(
        f"/api/tasks/{first['id']}/dependencies",
        json={"blocked_by_task_id": blocker["id"]},
        headers=headers,
    )
    assert duplicate.status_code == 409

    # Görev kendisine bağımlı olamaz.
    self_link = client.post(
        f"/api/tasks/{first['id']}/dependencies",
        json={"blocked_by_task_id": first["id"]},
        headers=headers,
    )
    assert self_link.status_code == 400

    # Döngü: blocker, first'e bağımlı olamaz.
    cycle = client.post(
        f"/api/tasks/{blocker['id']}/dependencies",
        json={"blocked_by_task_id": first["id"]},
        headers=headers,
    )
    assert cycle.status_code == 400

    # Zincir: first -> blocker -> third kurulabilir, döngü oluşmaz.
    chain = client.post(
        f"/api/tasks/{blocker['id']}/dependencies",
        json={"blocked_by_task_id": third["id"]},
        headers=headers,
    )
    assert chain.status_code == 201
    deep_cycle = client.post(
        f"/api/tasks/{third['id']}/dependencies",
        json={"blocked_by_task_id": first["id"]},
        headers=headers,
    )
    assert deep_cycle.status_code == 400

    removed = client.delete(
        f"/api/tasks/{first['id']}/dependencies/{blocker['id']}", headers=headers
    )
    assert removed.status_code == 200
    assert removed.json()["blocked_by"] == []


def test_planning_requires_membership(client, auth, project):
    headers, _ = auth
    viewer_headers, viewer = register_user(client, full_name="İzleyici")
    added = client.post(
        f"/api/projects/{project['id']}/members",
        json={"email": viewer["email"], "role": "viewer"},
        headers=headers,
    )
    assert added.status_code == 201

    milestone_denied = client.post(
        f"/api/projects/{project['id']}/milestones",
        json={"title": "Yetkisiz"},
        headers=viewer_headers,
    )
    assert milestone_denied.status_code == 403

    release_denied = client.post(
        f"/api/projects/{project['id']}/releases",
        json={"version": "v0.0.1"},
        headers=viewer_headers,
    )
    assert release_denied.status_code == 403

    # İzleyici listeleri okuyabilir.
    assert (
        client.get(f"/api/projects/{project['id']}/milestones", headers=viewer_headers).status_code
        == 200
    )
    assert (
        client.get(f"/api/projects/{project['id']}/releases", headers=viewer_headers).status_code
        == 200
    )

    stranger_headers, _ = register_user(client)
    assert (
        client.get(
            f"/api/projects/{project['id']}/milestones", headers=stranger_headers
        ).status_code
        == 404
    )
