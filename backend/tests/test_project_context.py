"""Proje bağlantıları ve notları testleri."""

from tests.conftest import register_user


def _add_member(client, project_id: int, headers, user: dict, role: str) -> None:
    response = client.post(
        f"/api/projects/{project_id}/members",
        json={"email": user["email"], "role": role},
        headers=headers,
    )
    assert response.status_code == 201, response.text


def test_link_crud_validation_and_activity(client, auth, project):
    headers, _ = auth

    created = client.post(
        f"/api/projects/{project['id']}/links",
        json={"label": "Depo", "url": "https://github.com/example/repo", "kind": "repo"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    link = created.json()
    assert link["kind"] == "repo"
    assert link["project_id"] == project["id"]

    listing = client.get(f"/api/projects/{project['id']}/links", headers=headers)
    assert listing.status_code == 200
    assert [item["label"] for item in listing.json()] == ["Depo"]

    updated = client.patch(
        f"/api/projects/{project['id']}/links/{link['id']}",
        json={"label": "Depo (GitHub)", "kind": "ci"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["label"] == "Depo (GitHub)"
    assert updated.json()["kind"] == "ci"

    # Web bağlantıları yalnızca http(s) olabilir.
    invalid = client.post(
        f"/api/projects/{project['id']}/links",
        json={"label": "Kötü", "url": "ftp://example.com"},
        headers=headers,
    )
    assert invalid.status_code == 422

    local_repo = client.post(
        f"/api/projects/{project['id']}/links",
        json={"label": "Yerel depo", "url": "local-folder://aierol", "kind": "local"},
        headers=headers,
    )
    assert local_repo.status_code == 201, local_repo.text
    assert local_repo.json()["kind"] == "local"

    invalid_local_repo = client.post(
        f"/api/projects/{project['id']}/links",
        json={"label": "Hatalı yerel depo", "url": "local-folder://aierol", "kind": "repo"},
        headers=headers,
    )
    assert invalid_local_repo.status_code == 422

    blank_label = client.post(
        f"/api/projects/{project['id']}/links",
        json={"label": "   ", "url": "https://example.com"},
        headers=headers,
    )
    assert blank_label.status_code == 422

    activity = client.get(f"/api/projects/{project['id']}/activity", headers=headers).json()[
        "items"
    ]
    actions = [item["action"] for item in activity]
    assert "link.created" in actions
    assert "link.updated" in actions

    deleted = client.delete(f"/api/projects/{project['id']}/links/{link['id']}", headers=headers)
    assert deleted.status_code == 204
    deleted_local = client.delete(
        f"/api/projects/{project['id']}/links/{local_repo.json()['id']}", headers=headers
    )
    assert deleted_local.status_code == 204
    assert client.get(f"/api/projects/{project['id']}/links", headers=headers).json() == []


def test_link_requires_membership(client, auth, project):
    headers, _ = auth
    stranger_headers, _ = register_user(client)
    viewer_headers, viewer = register_user(client, full_name="İzleyici")
    _add_member(client, project["id"], headers, viewer, "viewer")

    assert (
        client.get(f"/api/projects/{project['id']}/links", headers=stranger_headers).status_code
        == 404
    )
    forbidden = client.post(
        f"/api/projects/{project['id']}/links",
        json={"label": "Depo", "url": "https://example.com"},
        headers=viewer_headers,
    )
    assert forbidden.status_code == 403


def test_note_crud_and_edit_permissions(client, auth, project):
    headers, _ = auth
    author_headers, author = register_user(client, full_name="Not Yazarı")
    peer_headers, peer = register_user(client, full_name="Diğer Üye")
    admin_headers, admin = register_user(client, full_name="Yönetici")
    viewer_headers, viewer = register_user(client, full_name="İzleyici")

    _add_member(client, project["id"], headers, author, "member")
    _add_member(client, project["id"], headers, peer, "member")
    _add_member(client, project["id"], headers, admin, "admin")
    _add_member(client, project["id"], headers, viewer, "viewer")

    created = client.post(
        f"/api/projects/{project['id']}/notes",
        json={"title": "Kurulum", "body": "# Başlık\n\n- madde"},
        headers=author_headers,
    )
    assert created.status_code == 201, created.text
    note = created.json()
    assert note["author"]["email"] == author["email"]

    # İzleyici not oluşturamaz.
    denied = client.post(
        f"/api/projects/{project['id']}/notes",
        json={"title": "Yetkisiz"},
        headers=viewer_headers,
    )
    assert denied.status_code == 403

    # Yazar kendi notunu düzenleyebilir.
    edited = client.patch(
        f"/api/projects/{project['id']}/notes/{note['id']}",
        json={"body": "## Güncel\n\nYeni içerik"},
        headers=author_headers,
    )
    assert edited.status_code == 200
    assert edited.json()["body"].startswith("## Güncel")

    # Başka bir üye düzenleyemez, yönetici düzenleyebilir.
    peer_denied = client.patch(
        f"/api/projects/{project['id']}/notes/{note['id']}",
        json={"title": "Devralındı"},
        headers=peer_headers,
    )
    assert peer_denied.status_code == 403

    admin_edit = client.patch(
        f"/api/projects/{project['id']}/notes/{note['id']}",
        json={"title": "Devralındı"},
        headers=admin_headers,
    )
    assert admin_edit.status_code == 200
    assert admin_edit.json()["title"] == "Devralındı"

    viewer_listing = client.get(f"/api/projects/{project['id']}/notes", headers=viewer_headers)
    assert viewer_listing.status_code == 200
    assert len(viewer_listing.json()) == 1

    deleted = client.delete(
        f"/api/projects/{project['id']}/notes/{note['id']}", headers=author_headers
    )
    assert deleted.status_code == 204
    assert client.get(f"/api/projects/{project['id']}/notes", headers=author_headers).json() == []


def test_note_title_validation(client, auth, project):
    headers, _ = auth
    blank = client.post(
        f"/api/projects/{project['id']}/notes",
        json={"title": "   ", "body": "içerik"},
        headers=headers,
    )
    assert blank.status_code == 422
