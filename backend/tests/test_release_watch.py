"""Sürüm–izleme ilişkisi: deploy'dan kısa süre sonra düşen servis ve geri alma adayı."""

from datetime import UTC, datetime, timedelta

import pytest

from tests.test_incidents import _check, _create_service, _incidents, _notifications
from tests.test_monitoring import fake_http  # noqa: F401 (fixture)


def _release(
    client,
    headers,
    project_id: int,
    *,
    version: str = "v1.4.2",
    environment: str = "production",
    release_status: str = "deployed",
    minutes_ago: int | None = 10,
) -> dict:
    """`minutes_ago=None`: deploy zamanı gönderilmez (henüz yayınlanmamış sürüm)."""
    deployed_at = (
        datetime.now(UTC) - timedelta(minutes=minutes_ago) if minutes_ago is not None else None
    )
    response = client.post(
        f"/api/projects/{project_id}/releases",
        json={
            "version": version,
            "environment": environment,
            "status": release_status,
            "deployed_at": deployed_at.isoformat() if deployed_at else None,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def _get_release(client, headers, project_id: int, release_id: int) -> dict:
    releases = client.get(f"/api/projects/{project_id}/releases", headers=headers).json()
    return next(item for item in releases if item["id"] == release_id)


def _down_message(client, headers) -> str:
    down = [item for item in _notifications(client, headers) if item["type"] == "service_down"]
    assert len(down) == 1
    return down[0]["message"]


def test_outage_after_production_deploy_flags_release(
    client,
    auth,
    project,
    fake_http,  # noqa: F811
    monkeypatch,
):
    headers, _ = auth
    project_id = project["id"]
    release = _release(client, headers, project_id)
    assert release["rollback_candidate"] is False
    service_id = _create_service(client, headers, project_id)

    _check(client, headers, service_id, monkeypatch, 503, times=2)

    [incident] = _incidents(client, headers, project_id)
    assert incident["suspected_release"]["id"] == release["id"]
    assert incident["suspected_release"]["version"] == "v1.4.2"
    assert "Şüpheli sürüm: v1.4.2 deploy'undan" in incident["description"]
    assert "Şüpheli sürüm: v1.4.2 deploy'undan 10 dk sonra." in _down_message(client, headers)

    flagged = _get_release(client, headers, project_id, release["id"])
    assert flagged["rollback_candidate"] is True
    assert [item["id"] for item in flagged["incidents"]] == [incident["id"]]
    activity = client.get(f"/api/projects/{project_id}/activity", headers=headers).json()["items"]
    assert any(item["action"] == "release.rollback_candidate" for item in activity)

    # Postmortem taslağı şüpheli sürümü zaman çizelgesine ve kök nedene yazar.
    note = client.post(f"/api/tasks/{incident['id']}/postmortem", headers=headers).json()
    assert "v1.4.2 production'a deploy edildi" in note["body"]
    assert "Şüpheli sürüm: **v1.4.2**" in note["body"]

    # Geri alınan sürüm aday olmaktan çıkar.
    rolled_back = client.patch(
        f"/api/projects/{project_id}/releases/{release['id']}",
        json={"status": "rolled_back"},
        headers=headers,
    )
    assert rolled_back.status_code == 200, rolled_back.text
    assert rolled_back.json()["rollback_candidate"] is False


@pytest.mark.parametrize(
    "release_kwargs",
    [
        {"environment": "staging"},
        {"minutes_ago": 45},
        {"release_status": "planned"},
        {"release_status": "rolled_back"},
    ],
    ids=["staging", "pencere-disi", "planlanan", "geri-alinan"],
)
def test_unrelated_releases_are_not_suspected(
    client,
    auth,
    project,
    fake_http,  # noqa: F811
    monkeypatch,
    release_kwargs,
):
    headers, _ = auth
    project_id = project["id"]
    release = _release(client, headers, project_id, **release_kwargs)
    service_id = _create_service(client, headers, project_id)

    _check(client, headers, service_id, monkeypatch, 503, times=2)

    [incident] = _incidents(client, headers, project_id)
    assert incident["suspected_release"] is None
    assert "Şüpheli sürüm" not in _down_message(client, headers)
    assert _get_release(client, headers, project_id, release["id"])["rollback_candidate"] is False


def test_latest_production_deploy_in_window_is_suspected(
    client,
    auth,
    project,
    fake_http,  # noqa: F811
    monkeypatch,
):
    headers, _ = auth
    project_id = project["id"]
    older = _release(client, headers, project_id, version="v1.0", minutes_ago=25)
    newer = _release(client, headers, project_id, version="v1.1", minutes_ago=5)
    service_id = _create_service(client, headers, project_id)

    _check(client, headers, service_id, monkeypatch, 503, times=2)

    [incident] = _incidents(client, headers, project_id)
    assert incident["suspected_release"]["id"] == newer["id"]
    assert _get_release(client, headers, project_id, older["id"])["rollback_candidate"] is False


def test_release_is_flagged_even_without_incident_tasks(
    client,
    auth,
    project,
    fake_http,  # noqa: F811
    monkeypatch,
):
    headers, _ = auth
    project_id = project["id"]
    client.patch(
        f"/api/projects/{project_id}", json={"incident_tasks_enabled": False}, headers=headers
    )
    release = _release(client, headers, project_id)
    service_id = _create_service(client, headers, project_id)

    _check(client, headers, service_id, monkeypatch, 503, times=2)

    assert _incidents(client, headers, project_id) == []
    assert "Şüpheli sürüm: v1.4.2" in _down_message(client, headers)
    flagged = _get_release(client, headers, project_id, release["id"])
    assert flagged["rollback_candidate"] is True
    assert flagged["incidents"] == []


def test_rollback_flag_can_be_cleared_and_release_deleted(
    client,
    auth,
    project,
    fake_http,  # noqa: F811
    monkeypatch,
):
    headers, _ = auth
    project_id = project["id"]
    release = _release(client, headers, project_id)
    service_id = _create_service(client, headers, project_id)
    _check(client, headers, service_id, monkeypatch, 503, times=2)
    [incident] = _incidents(client, headers, project_id)

    cleared = client.patch(
        f"/api/projects/{project_id}/releases/{release['id']}",
        json={"rollback_candidate": False},
        headers=headers,
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["rollback_candidate"] is False
    assert cleared.json()["status"] == "deployed"

    deleted = client.delete(f"/api/projects/{project_id}/releases/{release['id']}", headers=headers)
    assert deleted.status_code == 204
    task = client.get(f"/api/tasks/{incident['id']}", headers=headers).json()
    assert task["suspected_release"] is None
