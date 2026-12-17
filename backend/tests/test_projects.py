"""Proje, üyelik ve yetki testleri."""

from tests.conftest import register_user


def test_project_crud_and_listing(client, auth, project):
    headers, user = auth

    listing = client.get("/api/projects", headers=headers)
    assert listing.status_code == 200
    projects = listing.json()
    assert any(item["id"] == project["id"] for item in projects)
    current = next(item for item in projects if item["id"] == project["id"])
    assert current["my_role"] == "owner"
    assert current["member_count"] == 1
    assert current["task_count"] == 0

    detail = client.get(f"/api/projects/{project['id']}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["key"] == project["key"]

    updated = client.patch(
        f"/api/projects/{project['id']}",
        json={"name": "Yeni Ad", "description": "Güncel açıklama"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Yeni Ad"

    activity = client.get(f"/api/projects/{project['id']}/activity", headers=headers)
    assert activity.status_code == 200
    actions = [item["action"] for item in activity.json()["items"]]
    assert "project.created" in actions
    assert "project.updated" in actions


def test_duplicate_project_key_rejected(client, auth, project):
    headers, _ = auth
    response = client.post(
        "/api/projects",
        json={"key": project["key"], "name": "Kopya Proje"},
        headers=headers,
    )
    assert response.status_code == 409


def test_member_management_and_permissions(client, auth, project):
    headers, _ = auth
    viewer_headers, viewer = register_user(client, full_name="İzleyici Kullanıcı")

    added = client.post(
        f"/api/projects/{project['id']}/members",
        json={"email": viewer["email"], "role": "viewer"},
        headers=headers,
    )
    assert added.status_code == 201
    assert added.json()["role"] == "viewer"

    members = client.get(f"/api/projects/{project['id']}/members", headers=headers).json()
    roles = {item["user"]["email"]: item["role"] for item in members}
    assert roles[viewer["email"]] == "viewer"

    # İzleyici görev oluşturamaz ama okuyabilir.
    forbidden = client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"title": "Yetkisiz görev"},
        headers=viewer_headers,
    )
    assert forbidden.status_code == 403
    assert (
        client.get(f"/api/projects/{project['id']}/tasks", headers=viewer_headers).status_code
        == 200
    )

    # Üye olmayan kullanıcı projeyi göremez.
    stranger_headers, _ = register_user(client)
    assert client.get(f"/api/projects/{project['id']}", headers=stranger_headers).status_code == 404

    removed = client.delete(
        f"/api/projects/{project['id']}/members/{viewer['id']}", headers=headers
    )
    assert removed.status_code == 204
    assert client.get(f"/api/projects/{project['id']}", headers=viewer_headers).status_code == 404


def test_project_delete_cascades(client, auth, project):
    headers, _ = auth
    created = client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"title": "Silinecek görev", "status": "todo"},
        headers=headers,
    )
    assert created.status_code == 201

    response = client.delete(f"/api/projects/{project['id']}", headers=headers)
    assert response.status_code == 204
    assert client.get(f"/api/projects/{project['id']}", headers=headers).status_code == 404
