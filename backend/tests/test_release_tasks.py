"""Sürüm–görev bağı ve changelog testleri."""

from datetime import timedelta

from sqlmodel import Session

from app.core.security import utcnow
from app.db.session import engine
from app.models.task import Task
from tests.conftest import register_user
from tests.test_monitoring import fake_http  # noqa: F401 (fixture)
from tests.test_postmortem import _close, _open_incident
from tests.test_release_watch import _release


def _task(client, headers, project_id: int, title: str, **extra) -> dict:
    response = client.post(
        f"/api/projects/{project_id}/tasks", json={"title": title, **extra}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


def _done(client, headers, project_id: int, title: str, **extra) -> dict:
    task = _task(client, headers, project_id, title, **extra)
    _close(client, headers, task["id"])
    return task


def _backdate_completion(task_id: int, hours: int) -> None:
    with Session(engine) as session:
        task = session.get(Task, task_id)
        assert task is not None
        task.completed_at = utcnow() - timedelta(hours=hours)
        session.add(task)
        session.commit()


def test_task_release_link_and_filter(client, auth, project):
    headers, _ = auth
    project_id = project["id"]
    release = _release(
        client, headers, project_id, version="v2.0", release_status="planned", minutes_ago=None
    )

    linked = _task(client, headers, project_id, "Sürümlü görev", release_id=release["id"])
    assert linked["release"]["id"] == release["id"]
    assert linked["release"]["version"] == "v2.0"
    _task(client, headers, project_id, "Sürümsüz görev")

    listed = client.get(
        f"/api/projects/{project_id}/tasks?release_id={release['id']}", headers=headers
    ).json()
    assert [task["id"] for task in listed["items"]] == [linked["id"]]

    cleared = client.patch(f"/api/tasks/{linked['id']}", json={"release_id": None}, headers=headers)
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["release"] is None

    # Başka projenin sürümü bağlanamaz.
    other_headers, _ = register_user(client)
    other_project = client.post(
        "/api/projects", json={"key": "OTHREL", "name": "Başka proje"}, headers=other_headers
    )
    assert other_project.status_code == 201, other_project.text
    foreign = _release(client, other_headers, other_project.json()["id"])
    rejected = client.patch(
        f"/api/tasks/{linked['id']}", json={"release_id": foreign["id"]}, headers=headers
    )
    assert rejected.status_code == 400


def test_collect_done_tasks_since_previous_release(client, auth, project):
    headers, _ = auth
    project_id = project["id"]
    previous = _release(client, headers, project_id, version="v1.0", minutes_ago=60)
    current = _release(
        client, headers, project_id, version="v1.1", release_status="planned", minutes_ago=None
    )

    shipped = _done(client, headers, project_id, "Önceki sürümle çıktı")
    _backdate_completion(shipped["id"], hours=2)
    collected_a = _done(client, headers, project_id, "Yeni özellik")
    collected_b = _done(client, headers, project_id, "Başka iş")
    _task(client, headers, project_id, "Henüz bitmedi")
    already = _done(client, headers, project_id, "Zaten bağlı", release_id=previous["id"])

    response = client.post(
        f"/api/projects/{project_id}/releases/{current['id']}/collect", headers=headers
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["added"] == 2
    assert result["since"] is not None
    assert result["release"]["task_count"] == 2
    assert result["release"]["done_task_count"] == 2

    linked = client.get(
        f"/api/projects/{project_id}/tasks?release_id={current['id']}", headers=headers
    ).json()["items"]
    assert {task["id"] for task in linked} == {collected_a["id"], collected_b["id"]}
    assert (
        client.get(f"/api/tasks/{already['id']}", headers=headers).json()["release"]["id"]
        == (previous["id"])
    )

    # İkinci çağrı aynı görevleri tekrar eklemez.
    again = client.post(
        f"/api/projects/{project_id}/releases/{current['id']}/collect", headers=headers
    )
    assert again.json()["added"] == 0
    activity = client.get(f"/api/projects/{project_id}/activity", headers=headers).json()["items"]
    assert sum(item["action"] == "release.tasks_collected" for item in activity) == 1


def test_changelog_groups_fixes(client, auth, project, fake_http, monkeypatch):  # noqa: F811
    headers, _ = auth
    project_id = project["id"]
    key = project["key"]
    release = _release(client, headers, project_id, version="v3.0", minutes_ago=90)
    bug_label = client.post(
        f"/api/projects/{project_id}/labels", json={"name": "Bug"}, headers=headers
    ).json()

    feature = _done(client, headers, project_id, "Kanban sayfalama", release_id=release["id"])
    bug = _done(
        client,
        headers,
        project_id,
        "Yanlış toplam",
        release_id=release["id"],
        label_ids=[bug_label["id"]],
    )
    _task(client, headers, project_id, "Yarım iş", release_id=release["id"])
    _, incident = _open_incident(client, headers, project_id, monkeypatch)
    client.patch(
        f"/api/tasks/{incident['id']}", json={"release_id": release["id"]}, headers=headers
    )
    _close(client, headers, incident["id"])

    response = client.get(
        f"/api/projects/{project_id}/releases/{release['id']}/changelog", headers=headers
    )
    assert response.status_code == 200, response.text
    changelog = response.json()
    assert changelog["task_count"] == 3
    markdown = changelog["markdown"]
    assert markdown.startswith("## v3.0 — ")
    features, fixes = markdown.split("### Düzeltmeler")
    assert "### Yeni özellikler ve iyileştirmeler" in features
    assert f"- {key}-{feature['number']} Kanban sayfalama" in features
    assert f"- {key}-{bug['number']} Yanlış toplam" in fixes
    assert f"- {key}-{incident['number']} " in fixes
    assert "Yarım iş" not in markdown


def test_empty_changelog_and_release_deletion(client, auth, project):
    headers, _ = auth
    project_id = project["id"]
    release = _release(
        client, headers, project_id, version="v4.0", release_status="planned", minutes_ago=None
    )
    changelog = client.get(
        f"/api/projects/{project_id}/releases/{release['id']}/changelog", headers=headers
    ).json()
    assert changelog["task_count"] == 0
    assert "## v4.0 — yayınlanmadı" in changelog["markdown"]
    assert "tamamlanmış görev yok" in changelog["markdown"]

    task = _task(client, headers, project_id, "Bağlı görev", release_id=release["id"])
    deleted = client.delete(f"/api/projects/{project_id}/releases/{release['id']}", headers=headers)
    assert deleted.status_code == 204
    assert client.get(f"/api/tasks/{task['id']}", headers=headers).json()["release"] is None
