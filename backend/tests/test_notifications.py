"""Uygulama içi bildirim testleri."""

from tests.conftest import register_user


def _add_member(client, project_id: int, headers, user: dict, role: str = "member") -> None:
    response = client.post(
        f"/api/projects/{project_id}/members",
        json={"email": user["email"], "role": role},
        headers=headers,
    )
    assert response.status_code == 201, response.text


def _create_task(client, headers, project_id: int, title: str, **extra) -> dict:
    response = client.post(
        f"/api/projects/{project_id}/tasks",
        json={"title": title, **extra},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_assignment_notification(client, auth, project):
    headers, owner = auth
    member_headers, member = register_user(client, full_name="Atanan Üye")
    _add_member(client, project["id"], headers, member)

    task = _create_task(client, headers, project["id"], "Atama bildirimi", assignee_id=member["id"])

    notifications = client.get("/api/notifications", headers=member_headers).json()["items"]
    assert len(notifications) == 1
    assert notifications[0]["type"] == "assigned"
    assert notifications[0]["task_id"] == task["id"]
    assert notifications[0]["is_read"] is False

    # Kendine atama bildirim üretmez.
    own_task = _create_task(
        client, headers, project["id"], "Kendi görevim", assignee_id=owner["id"]
    )
    assert own_task["assignee"]["id"] == owner["id"]
    assert client.get("/api/notifications", headers=headers).json()["items"] == []


def test_comment_and_mention_notifications(client, auth, project):
    headers, owner = auth
    member_headers, member = register_user(client, full_name="Üye Kişi")
    _add_member(client, project["id"], headers, member)

    task = _create_task(client, headers, project["id"], "Bildirim görevi", assignee_id=member["id"])
    other = _create_task(client, headers, project["id"], "Yorumsuz görev")

    # Bahsetme: yalnızca mention bildirimi üretilir (yorum bildirimi tekrarlanmaz).
    client.post(
        f"/api/tasks/{task['id']}/comments",
        json={"body": "Merhaba @Üye Kişi, buna bakabilir misin?"},
        headers=headers,
    )
    notifications = client.get("/api/notifications", headers=member_headers).json()["items"]
    types = [item["type"] for item in notifications]
    assert types.count("mention") == 1
    assert types.count("comment") == 0

    # Görev sahibi, üyenin yorumunda bildirim alır.
    client.post(
        f"/api/tasks/{task['id']}/comments",
        json={"body": "Kontrol ettim, tamam."},
        headers=member_headers,
    )
    owner_notifications = client.get("/api/notifications", headers=headers).json()["items"]
    assert any(
        item["type"] == "comment" and item["task_id"] == task["id"] for item in owner_notifications
    )

    # Kendi görevine kendi yorumu bildirim üretmez.
    before = client.get("/api/notifications", headers=headers).json()["items"]
    client.post(
        f"/api/tasks/{other['id']}/comments",
        json={"body": "Not aldım."},
        headers=headers,
    )
    after = client.get("/api/notifications", headers=headers).json()["items"]
    assert len(after) == len(before)


def test_notification_read_endpoints(client, auth, project):
    headers, _ = auth
    member_headers, member = register_user(client, full_name="Bildirim Üyesi")
    _add_member(client, project["id"], headers, member)

    _create_task(client, headers, project["id"], "Birinci", assignee_id=member["id"])
    _create_task(client, headers, project["id"], "İkinci", assignee_id=member["id"])

    count = client.get("/api/notifications/unread-count", headers=member_headers).json()
    assert count["count"] == 2

    listing = client.get("/api/notifications", headers=member_headers).json()["items"]
    assert len(listing) == 2

    first = listing[0]
    read = client.patch(f"/api/notifications/{first['id']}/read", headers=member_headers)
    assert read.status_code == 200
    assert read.json()["is_read"] is True

    unread = client.get("/api/notifications?unread_only=true", headers=member_headers).json()[
        "items"
    ]
    assert len(unread) == 1

    # Başkasının bildirimi okunamaz.
    assert (
        client.patch(f"/api/notifications/{first['id']}/read", headers=headers).status_code == 404
    )

    assert client.post("/api/notifications/read-all", headers=member_headers).status_code == 204
    count = client.get("/api/notifications/unread-count", headers=member_headers).json()
    assert count["count"] == 0

    assert client.get("/api/notifications").status_code == 401
