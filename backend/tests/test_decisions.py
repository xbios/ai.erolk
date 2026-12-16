"""Mimari karar kaydı (ADR) testleri."""

from tests.conftest import register_user


def _add_member(client, headers, project_id: int, email: str, role: str = "member") -> None:
    response = client.post(
        f"/api/projects/{project_id}/members",
        json={"email": email, "role": role},
        headers=headers,
    )
    assert response.status_code == 201, response.text


def _create(client, headers, project_id: int, title: str, **extra) -> dict:
    response = client.post(
        f"/api/projects/{project_id}/decisions",
        json={"title": title, **extra},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def _url(project_id: int, decision_id: int | None = None) -> str:
    base = f"/api/projects/{project_id}/decisions"
    return base if decision_id is None else f"{base}/{decision_id}"


def test_decision_numbering_and_accept_flow(client, auth, project):
    headers, owner = auth
    member_headers, member = register_user(client, full_name="Karar Üyesi")
    _add_member(client, headers, project["id"], member["email"])

    first = _create(
        client,
        headers,
        project["id"],
        "  Veritabanı olarak PostgreSQL  ",
        context="Çok kullanıcılı yazma gerekiyor.",
        decision="PostgreSQL kullanacağız.",
        consequences="Docker Compose gerekecek.",
    )
    assert first["number"] == 1
    assert first["title"] == "Veritabanı olarak PostgreSQL"
    assert first["status"] == "proposed"
    assert first["decided_at"] is None
    assert first["author"]["id"] == owner["id"]

    second = _create(client, headers, project["id"], "Kuyruk için ARQ")
    assert second["number"] == 2

    listing = client.get(_url(project["id"]), headers=member_headers).json()
    assert [item["number"] for item in listing] == [2, 1]

    accepted = client.patch(
        _url(project["id"], first["id"]), json={"status": "accepted"}, headers=headers
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["decided_at"] is not None

    notifications = client.get("/api/notifications", headers=member_headers).json()["items"]
    assert [item["type"] for item in notifications] == ["decision"]
    assert "ADR-001" in notifications[0]["message"]
    assert notifications[0]["task_id"] is None
    # Kararı kabul eden kişiye bildirim gitmez.
    own = client.get("/api/notifications", headers=headers).json()["items"]
    assert all(item["type"] != "decision" for item in own)

    # Tekrar "accepted" göndermek yeni bildirim üretmez.
    client.patch(_url(project["id"], first["id"]), json={"title": "PostgreSQL"}, headers=headers)
    client.patch(_url(project["id"], first["id"]), json={"status": "accepted"}, headers=headers)
    assert len(client.get("/api/notifications", headers=member_headers).json()["items"]) == 1

    back = client.patch(
        _url(project["id"], first["id"]), json={"status": "proposed"}, headers=headers
    ).json()
    assert back["decided_at"] is None

    activity = client.get(f"/api/projects/{project['id']}/activity", headers=headers).json()[
        "items"
    ]
    actions = {item["action"] for item in activity}
    assert {"decision.created", "decision.status_changed", "decision.updated"} <= actions


def test_supersede_on_create_and_patch(client, auth, project):
    headers, _ = auth
    old = _create(client, headers, project["id"], "Oturum için localStorage", status="accepted")
    assert old["decided_at"] is not None

    # Önerilen bir karar başka bir kararın yerine geçemez.
    rejected = client.post(
        _url(project["id"]),
        json={"title": "Taslak cookie", "supersedes_id": old["id"]},
        headers=headers,
    )
    assert rejected.status_code == 400

    new = _create(
        client,
        headers,
        project["id"],
        "Oturum için httpOnly cookie",
        status="accepted",
        supersedes_id=old["id"],
    )
    assert [item["id"] for item in new["supersedes"]] == [old["id"]]

    old_now = client.get(_url(project["id"], old["id"]), headers=headers).json()
    assert old_now["status"] == "superseded"
    assert old_now["superseded_by"]["id"] == new["id"]

    # Zaten yerine yenisi geçmiş karar tekrar değiştirilemez.
    again = client.post(
        _url(project["id"]),
        json={"title": "Üçüncü yol", "status": "accepted", "supersedes_id": old["id"]},
        headers=headers,
    )
    assert again.status_code == 400

    # PATCH ile bağlama: hedef kabul edilmiş olmalı, kendisi olamaz, durum çelişemez.
    draft = _create(client, headers, project["id"], "Henüz taslak")
    target = _create(client, headers, project["id"], "Değişecek karar", status="accepted")
    url = _url(project["id"], target["id"])
    assert (
        client.patch(url, json={"superseded_by_id": draft["id"]}, headers=headers).status_code
        == 400
    )
    assert (
        client.patch(url, json={"superseded_by_id": target["id"]}, headers=headers).status_code
        == 400
    )
    assert client.patch(url, json={"status": "superseded"}, headers=headers).status_code == 400
    conflicting = client.patch(
        url, json={"superseded_by_id": new["id"], "status": "deprecated"}, headers=headers
    )
    assert conflicting.status_code == 400

    linked = client.patch(url, json={"superseded_by_id": new["id"]}, headers=headers)
    assert linked.status_code == 200, linked.text
    assert linked.json()["status"] == "superseded"

    # Yeniden kabul edilince bağlantı temizlenir.
    restored = client.patch(url, json={"status": "accepted"}, headers=headers).json()
    assert restored["superseded_by"] is None

    # Yeni durumla "superseded" oluşturulamaz.
    invalid = client.post(
        _url(project["id"]), json={"title": "Doğrudan", "status": "superseded"}, headers=headers
    )
    assert invalid.status_code == 422


def test_supersede_rejects_other_project_decision(client, auth, project):
    headers, _ = auth
    other = client.post(
        "/api/projects", json={"key": "ADROTH", "name": "Diğer"}, headers=headers
    ).json()
    foreign = _create(client, headers, other["id"], "Yabancı karar", status="accepted")
    local = _create(client, headers, project["id"], "Yerel karar", status="accepted")

    response = client.patch(
        _url(project["id"], local["id"]), json={"superseded_by_id": foreign["id"]}, headers=headers
    )
    assert response.status_code == 400
    assert client.get(_url(project["id"], foreign["id"]), headers=headers).status_code == 404


def test_decision_permissions_and_delete_rules(client, auth, project):
    headers, _ = auth
    member_headers, member = register_user(client, full_name="Üye")
    viewer_headers, viewer = register_user(client, full_name="İzleyici")
    outsider_headers, _ = register_user(client, full_name="Yabancı")
    _add_member(client, headers, project["id"], member["email"])
    _add_member(client, headers, project["id"], viewer["email"], role="viewer")

    assert client.get(_url(project["id"]), headers=outsider_headers).status_code == 404
    assert client.get(_url(project["id"]), headers=viewer_headers).status_code == 200
    viewer_create = client.post(
        _url(project["id"]), json={"title": "İzleyici kararı"}, headers=viewer_headers
    )
    assert viewer_create.status_code == 403

    owners = _create(client, headers, project["id"], "Sahibin kararı")
    # Üye düzenleyebilir ama başkasının kararını silemez.
    edited = client.patch(
        _url(project["id"], owners["id"]), json={"context": "  Ek bağlam  "}, headers=member_headers
    )
    assert edited.status_code == 200
    assert edited.json()["context"] == "Ek bağlam"
    forbidden = client.delete(_url(project["id"], owners["id"]), headers=member_headers)
    assert forbidden.status_code == 403

    members = _create(client, member_headers, project["id"], "Üyenin kararı")
    assert (
        client.delete(_url(project["id"], members["id"]), headers=member_headers).status_code == 204
    )

    # Yerine geçmiş karar silinemez; yerine geçilen (eski) karar silinebilir.
    old = _create(client, headers, project["id"], "Eski", status="accepted")
    new = _create(
        client, headers, project["id"], "Yeni", status="accepted", supersedes_id=old["id"]
    )
    blocked = client.delete(_url(project["id"], new["id"]), headers=headers)
    assert blocked.status_code == 409
    assert client.delete(_url(project["id"], old["id"]), headers=headers).status_code == 204
    assert client.delete(_url(project["id"], new["id"]), headers=headers).status_code == 204

    # Silinen numara tekrar kullanılmaz.
    latest = _create(client, headers, project["id"], "Sonraki")
    assert latest["number"] == new["number"] + 1


def test_project_delete_removes_linked_decisions(client, auth):
    headers, _ = auth
    project = client.post(
        "/api/projects", json={"key": "ADRDEL", "name": "Silinecek"}, headers=headers
    ).json()
    old = _create(client, headers, project["id"], "Eski", status="accepted")
    _create(client, headers, project["id"], "Yeni", status="accepted", supersedes_id=old["id"])

    assert client.delete(f"/api/projects/{project['id']}", headers=headers).status_code == 204
    assert client.get(_url(project["id"]), headers=headers).status_code == 404
