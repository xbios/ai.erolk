"""Görev, yorum ve pano sıralaması testleri."""

from datetime import date, timedelta
from uuid import uuid4


def _create_task(client, headers, project_id, **overrides):
    payload = {"title": "Örnek görev", "status": "todo", "priority": "medium"}
    payload.update(overrides)
    response = client.post(f"/api/projects/{project_id}/tasks", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_task_lifecycle(client, auth, project):
    headers, user = auth
    task = _create_task(
        client,
        headers,
        project["id"],
        title="Kritik hata düzeltmesi",
        priority="urgent",
        due_date=(date.today() + timedelta(days=3)).isoformat(),
        estimate_hours=4.5,
        assignee_id=user["id"],
    )
    assert task["status"] == "todo"
    assert task["assignee"]["id"] == user["id"]
    assert task["position"] == 0

    second = _create_task(client, headers, project["id"], title="İkinci görev")
    assert second["position"] == 1

    listing = client.get(f"/api/projects/{project['id']}/tasks", headers=headers).json()["items"]
    assert len(listing) == 2

    filtered = client.get(
        f"/api/projects/{project['id']}/tasks",
        params={"status": "todo", "q": "kritik"},
        headers=headers,
    ).json()["items"]
    assert len(filtered) == 1
    assert filtered[0]["id"] == task["id"]

    updated = client.patch(
        f"/api/tasks/{task['id']}",
        json={"priority": "high", "description": "Detaylı açıklama"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["priority"] == "high"

    moved = client.patch(
        f"/api/tasks/{task['id']}/move",
        json={"status": "in_progress", "position": 0},
        headers=headers,
    )
    assert moved.status_code == 200
    assert moved.json()["status"] == "in_progress"

    done = client.patch(f"/api/tasks/{task['id']}", json={"status": "done"}, headers=headers)
    assert done.status_code == 200
    assert done.json()["completed_at"] is not None

    activity = client.get(f"/api/projects/{project['id']}/activity", headers=headers).json()[
        "items"
    ]
    actions = [item["action"] for item in activity]
    assert actions.count("task.created") >= 2
    assert "task.status_changed" in actions


def test_comments_flow(client, auth, project):
    headers, _ = auth
    task = _create_task(client, headers, project["id"])

    created = client.post(
        f"/api/tasks/{task['id']}/comments", json={"body": "İlk yorum"}, headers=headers
    )
    assert created.status_code == 201
    assert created.json()["body"] == "İlk yorum"

    comments = client.get(f"/api/tasks/{task['id']}/comments", headers=headers).json()
    assert len(comments) == 1

    detail = client.get(f"/api/tasks/{task['id']}", headers=headers).json()
    assert detail["comment_count"] == 1

    deleted = client.delete(f"/api/comments/{comments[0]['id']}", headers=headers)
    assert deleted.status_code == 204
    assert client.get(f"/api/tasks/{task['id']}/comments", headers=headers).json() == []


def test_labels_on_tasks(client, auth, project):
    headers, _ = auth
    label = client.post(
        f"/api/projects/{project['id']}/labels",
        json={"name": "hata", "color": "#ef4444"},
        headers=headers,
    )
    assert label.status_code == 201
    label_id = label.json()["id"]

    task = _create_task(client, headers, project["id"], label_ids=[label_id])
    assert [item["name"] for item in task["labels"]] == ["hata"]

    cleared = client.patch(f"/api/tasks/{task['id']}", json={"label_ids": []}, headers=headers)
    assert cleared.json()["labels"] == []


def test_task_delete(client, auth, project):
    headers, _ = auth
    task = _create_task(client, headers, project["id"])
    assert client.delete(f"/api/tasks/{task['id']}", headers=headers).status_code == 204
    assert client.get(f"/api/tasks/{task['id']}", headers=headers).status_code == 404


def test_task_numbers_are_per_project(client, auth, project):
    headers, _ = auth
    other = client.post(
        "/api/projects",
        json={"name": "Diğer proje", "key": f"N{uuid4().hex[:5].upper()}"},
        headers=headers,
    )
    assert other.status_code == 201, other.text
    other_id = other.json()["id"]

    first = _create_task(client, headers, project["id"], title="Birinci")
    second = _create_task(client, headers, project["id"], title="İkinci")
    foreign = _create_task(client, headers, other_id, title="Başka projede")
    assert (first["number"], second["number"], foreign["number"]) == (1, 2, 1)

    # Silinen görevin numarası tekrar verilmez.
    assert client.delete(f"/api/tasks/{second['id']}", headers=headers).status_code == 204
    third = _create_task(client, headers, project["id"], title="Üçüncü")
    assert third["number"] == 3

    # Durum değişikliği numarayı etkilemez.
    moved = client.patch(
        f"/api/tasks/{first['id']}/move", json={"status": "done", "position": 0}, headers=headers
    ).json()
    assert moved["number"] == 1


def test_legacy_tasks_get_numbered_by_creation_order():
    from sqlalchemy import create_engine, inspect, text

    from app.db.upgrade import current_revision, head_revision, upgrade_database

    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE project (id INTEGER PRIMARY KEY)"))
        connection.execute(
            text("CREATE TABLE task (id INTEGER PRIMARY KEY, project_id INTEGER, created_at TEXT)")
        )
        connection.execute(text("INSERT INTO project (id) VALUES (1), (2)"))
        connection.execute(
            text(
                "INSERT INTO task (id, project_id, created_at) VALUES "
                "(10, 1, '2026-01-03'), (11, 2, '2026-01-01'), (12, 1, '2026-01-01'), "
                "(13, 1, '2026-01-02')"
            )
        )

    upgrade_database(engine)

    with engine.connect() as connection:
        numbers = dict(connection.execute(text("SELECT id, number FROM task")).all())
        counters = dict(connection.execute(text("SELECT id, last_task_number FROM project")).all())
        revision = current_revision(connection)
    assert revision == head_revision()
    assert numbers == {12: 1, 13: 2, 10: 3, 11: 1}
    assert counters == {1: 3, 2: 1}
    # 0001 benzersiz index olarak ekler, 0002 modeldeki gibi unique constraint'e çevirir.
    constraints = {item["name"] for item in inspect(engine).get_unique_constraints("task")}
    assert "uq_task_number" in constraints
    engine.dispose()
