"""İmleçli sayfalama ve toplu serileştirme (N+1) testleri."""

import pytest
from sqlalchemy import event

from app.db.session import engine
from tests.conftest import register_user


def _create_task(client, headers, project_id: int, title: str, **extra) -> dict:
    response = client.post(
        f"/api/projects/{project_id}/tasks", json={"title": title, **extra}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


def _collect(client, headers, url: str, limit: int) -> tuple[list[dict], list[dict]]:
    """Tüm sayfaları imleçle gezer; (öğeler, sayfa yanıtları) döner."""
    items: list[dict] = []
    pages: list[dict] = []
    cursor = None
    separator = "&" if "?" in url else "?"
    for _ in range(50):
        query = f"{separator}limit={limit}" + (f"&cursor={cursor}" if cursor else "")
        response = client.get(url + query, headers=headers)
        assert response.status_code == 200, response.text
        page = response.json()
        pages.append(page)
        items.extend(page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            return items, pages
    raise AssertionError("Sayfalama bitmedi")


def test_task_pages_cover_every_task_once_in_order(client, auth, project):
    headers, _ = auth
    created = [_create_task(client, headers, project["id"], f"Görev {i}") for i in range(7)]

    items, pages = _collect(client, headers, f"/api/projects/{project['id']}/tasks", limit=3)

    assert [len(page["items"]) for page in pages] == [3, 3, 1]
    assert sorted(item["id"] for item in items) == sorted(task["id"] for task in created)
    keys = [(item["position"], item["id"]) for item in items]
    assert keys == sorted(keys)
    assert pages[0]["total"] == 7
    assert all(page["total"] is None for page in pages[1:])


def test_task_list_filters_by_multiple_statuses(client, auth, project):
    headers, _ = auth
    _create_task(client, headers, project["id"], "Backlog işi", status="backlog")
    todo = _create_task(client, headers, project["id"], "Yapılacak iş", status="todo")
    done = _create_task(client, headers, project["id"], "Bitmiş iş", status="done")

    page = client.get(
        f"/api/projects/{project['id']}/tasks?status=todo&status=done", headers=headers
    ).json()

    assert {item["id"] for item in page["items"]} == {todo["id"], done["id"]}
    assert page["total"] == 2


@pytest.mark.parametrize("template", ["{n}", "#{n}", "{key}-{n}", "{key_lower}-{n}"])
def test_task_search_matches_task_number(client, auth, project, template):
    headers, _ = auth
    for i in range(3):
        _create_task(client, headers, project["id"], f"Sıradan iş {i}")
    target = _create_task(client, headers, project["id"], "Aranan iş")

    needle = template.format(
        n=target["number"], key=project["key"], key_lower=project["key"].lower()
    )
    page = client.get(
        f"/api/projects/{project['id']}/tasks", params={"q": needle}, headers=headers
    ).json()

    assert [item["id"] for item in page["items"]] == [target["id"]]


@pytest.mark.parametrize("cursor", ["bozuk!", "e30", "WzEsMiwzXQ", "WyJhIiwxXQ"])
def test_invalid_cursor_is_rejected(client, auth, project, cursor):
    """Bozuk base64, nesne, yanlış uzunluk ve yanlış tip imleçleri 422 döner."""
    headers, _ = auth
    response = client.get(
        f"/api/projects/{project['id']}/tasks", params={"cursor": cursor}, headers=headers
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "Geçersiz sayfa imleci"


def test_task_cursor_is_not_accepted_by_activity(client, auth, project):
    headers, _ = auth
    for i in range(3):
        _create_task(client, headers, project["id"], f"Görev {i}")
    cursor = client.get(f"/api/projects/{project['id']}/tasks?limit=1", headers=headers).json()[
        "next_cursor"
    ]

    response = client.get(
        f"/api/projects/{project['id']}/activity", params={"cursor": cursor}, headers=headers
    )
    assert response.status_code == 422


def _enrich(client, headers, project_id: int, task: dict, label_id: int, blocker_id: int) -> None:
    task_id = task["id"]
    client.patch(f"/api/tasks/{task_id}", json={"label_ids": [label_id]}, headers=headers)
    client.post(f"/api/tasks/{task_id}/checklist", json={"title": "Adım"}, headers=headers)
    client.post(f"/api/tasks/{task_id}/time", json={"hours": 1.5}, headers=headers)
    client.post(f"/api/tasks/{task_id}/comments", json={"body": "Not"}, headers=headers)
    client.post(
        f"/api/tasks/{task_id}/dependencies",
        json={"blocked_by_task_id": blocker_id},
        headers=headers,
    )


def _count_queries(client, headers, url: str) -> tuple[int, dict]:
    statements: list[str] = []

    def record(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        response = client.get(url, headers=headers)
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert response.status_code == 200, response.text
    return len(statements), response.json()


def test_task_page_query_count_does_not_grow_with_page_size(client, auth, project):
    """N+1 koruması: 3 ve 15 zengin görevlik sayfalar aynı sayıda sorgu atar."""
    headers, _ = auth
    label = client.post(
        f"/api/projects/{project['id']}/labels",
        json={"name": "perf", "color": "#64748b"},
        headers=headers,
    ).json()
    blocker = _create_task(client, headers, project["id"], "Engel")
    for i in range(15):
        task = _create_task(client, headers, project["id"], f"Zengin görev {i}")
        _enrich(client, headers, project["id"], task, label["id"], blocker["id"])

    url = f"/api/projects/{project['id']}/tasks"
    small, small_page = _count_queries(client, headers, f"{url}?limit=3")
    large, large_page = _count_queries(client, headers, f"{url}?limit=16")

    assert len(small_page["items"]) == 3
    assert len(large_page["items"]) == 16
    assert small == large, f"Sorgu sayısı sayfa boyutuyla artıyor: {small} → {large}"

    enriched = next(item for item in large_page["items"] if item["title"] == "Zengin görev 0")
    assert [label_item["name"] for label_item in enriched["labels"]] == ["perf"]
    assert [item["title"] for item in enriched["checklist"]] == ["Adım"]
    assert enriched["logged_hours"] == 1.5
    assert enriched["comment_count"] == 1
    assert [item["id"] for item in enriched["blocked_by"]] == [blocker["id"]]
    assert enriched["is_blocked"] is True


def test_activity_pages_are_newest_first_without_duplicates(client, auth, project):
    headers, _ = auth
    for i in range(5):
        _create_task(client, headers, project["id"], f"Aktivite {i}")

    items, pages = _collect(client, headers, f"/api/projects/{project['id']}/activity", limit=2)

    ids = [item["id"] for item in items]
    assert len(ids) == len(set(ids)) >= 6  # proje oluşturma + 5 görev
    stamps = [(item["created_at"], item["id"]) for item in items]
    assert stamps == sorted(stamps, reverse=True)
    assert len(pages) >= 3


def test_notification_pages(client, auth, project):
    headers, _ = auth
    member_headers, member = register_user(client, full_name="Bildirim Üyesi")
    client.post(
        f"/api/projects/{project['id']}/members",
        json={"email": member["email"], "role": "member"},
        headers=headers,
    )
    for i in range(5):
        _create_task(client, headers, project["id"], f"Atama {i}", assignee_id=member["id"])

    items, pages = _collect(client, member_headers, "/api/notifications", limit=2)

    assert [len(page["items"]) for page in pages] == [2, 2, 1]
    assert len({item["id"] for item in items}) == 5
    assert all(page["total"] is None for page in pages)
