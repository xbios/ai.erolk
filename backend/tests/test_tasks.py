"""Görev, yorum ve pano sıralaması testleri."""

from datetime import date, timedelta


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

    listing = client.get(f"/api/projects/{project['id']}/tasks", headers=headers).json()
    assert len(listing) == 2

    filtered = client.get(
        f"/api/projects/{project['id']}/tasks",
        params={"status": "todo", "q": "kritik"},
        headers=headers,
    ).json()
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

    activity = client.get(f"/api/projects/{project['id']}/activity", headers=headers).json()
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
