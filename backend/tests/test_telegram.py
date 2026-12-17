"""Telegram botu: hesap bağlama, komutlar ve bildirim teslimi (ağsız)."""

import asyncio
import random
from datetime import timedelta

import pytest
from sqlmodel import Session

from app.core.config import settings
from app.core.security import utcnow
from app.db.session import engine
from app.models.telegram import TelegramLink
from app.telegram import runtime
from app.telegram.bot import handle_update, mark_delivered, pending_deliveries
from app.telegram.client import TelegramApiError, TelegramClient
from app.telegram.state import bot_state
from tests.conftest import register_user


@pytest.fixture
def bot(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "123456:TEST-TOKEN")
    monkeypatch.setattr(bot_state, "username", "aierol_test_bot")


def _chat_id() -> int:
    # Gerçek Telegram kimlikleri gibi 32 bit sınırını aşan değerler.
    return random.randint(5_000_000_000, 9_000_000_000)


def _update(chat_id: int, text: str, chat_type: str = "private") -> dict:
    return {
        "update_id": 1,
        "message": {
            "chat": {"id": chat_id, "type": chat_type},
            "from": {"id": chat_id, "username": "tester"},
            "text": text,
        },
    }


def _send(chat_id: int, text: str, chat_type: str = "private") -> str:
    with Session(engine) as session:
        replies = handle_update(session, _update(chat_id, text, chat_type))
    assert len(replies) == 1
    assert replies[0].chat_id == chat_id
    return replies[0].text


def _link(client, headers) -> int:
    response = client.post("/api/telegram/link-code", headers=headers)
    assert response.status_code == 200, response.text
    chat_id = _chat_id()
    assert "bağlandı" in _send(chat_id, response.json()["start_command"])
    return chat_id


def test_link_code_requires_configured_bot(client, auth):
    headers, _ = auth
    status = client.get("/api/telegram", headers=headers).json()
    assert status["configured"] is False
    assert status["linked"] is False
    assert client.post("/api/telegram/link-code", headers=headers).status_code == 503


def test_link_flow_and_single_use_code(client, auth, bot):
    headers, _ = auth
    payload = client.post("/api/telegram/link-code", headers=headers).json()
    assert payload["deep_link"] == f"https://t.me/aierol_test_bot?start={payload['code']}"

    chat_id = _chat_id()
    assert "bağlandı" in _send(chat_id, payload["start_command"])

    status = client.get("/api/telegram", headers=headers).json()
    assert status["linked"] is True
    assert status["telegram_username"] == "tester"

    # Kod tek kullanımlık.
    assert "geçersiz" in _send(_chat_id(), payload["start_command"])


def test_expired_code_is_rejected(client, auth, bot):
    headers, user = auth
    code = client.post("/api/telegram/link-code", headers=headers).json()["code"]
    with Session(engine) as session:
        link = session.get(TelegramLink, _link_id(session, user["id"]))
        link.code_expires_at = utcnow() - timedelta(minutes=1)
        session.add(link)
        session.commit()
    assert "süresi dolmuş" in _send(_chat_id(), f"/start {code}")


def _link_id(session: Session, user_id: int) -> int:
    from sqlmodel import select

    link = session.exec(select(TelegramLink).where(TelegramLink.user_id == user_id)).one()
    return link.id or 0


def test_unlinked_and_group_chats(client, bot):
    assert "bağlı değil" in _send(_chat_id(), "/gorevler")
    assert "bağlı değil" in _send(_chat_id(), "merhaba")
    assert "özel sohbet" in _send(-_chat_id(), "/gorevler", chat_type="group")


def test_task_commands(client, auth, project, bot):
    headers, _ = auth
    chat_id = _link(client, headers)
    key = project["key"]

    created = _send(chat_id, f"/yeni {key.lower()} Telegram'dan görev")
    assert "oluşturuldu" in created
    listed = client.get(f"/api/projects/{project['id']}/tasks", headers=headers).json()["items"]
    task = next(item for item in listed if item["title"] == "Telegram'dan görev")
    task_id = task["id"]
    code = f"{key}-{task['number']}"
    assert f"<b>{code}</b>" in created
    assert task["assignee"] is not None

    assert code in _send(chat_id, "/gorevler")
    assert code in _send(chat_id, f"/gorevler {key}")
    assert "Telegram'dan görev" in _send(chat_id, f"/gorev {code.lower()}")
    # Eski biçim (kayıt kimliği) de çalışmaya devam eder.
    assert "Telegram'dan görev" in _send(chat_id, f"/gorev {task_id}")
    assert "bulunamadı" in _send(chat_id, f"/gorev {key}-9999")

    assert "İncelemede" in _send(chat_id, f"/durum {code} İnceleme")
    assert client.get(f"/api/tasks/{task_id}", headers=headers).json()["status"] == "in_review"

    assert "Tamamlandı" in _send(chat_id, f"/tamam #{task_id}")
    assert client.get(f"/api/tasks/{task_id}", headers=headers).json()["status"] == "done"
    assert "Açık görevin yok" in _send(chat_id, f"/gorevler {key}")

    # Aktivite akışı web arayüzüyle aynı şekilde dolar.
    actions = {
        item["action"]
        for item in client.get(f"/api/projects/{project['id']}/activity", headers=headers).json()[
            "items"
        ]
    }
    assert {"task.created", "task.status_changed"} <= actions

    assert "Bilinmeyen durum" in _send(chat_id, f"/durum {task_id} uçuyor")
    assert "projeniz yok" in _send(chat_id, "/yeni YOKYOK Başlık")
    assert "Kullanım" in _send(chat_id, "/yeni")
    assert "Bilinmeyen komut" in _send(chat_id, "/abc")
    assert key in _send(chat_id, "/projeler")


def test_commands_respect_project_permissions(client, auth, project, bot):
    headers, _ = auth
    task = client.post(
        f"/api/projects/{project['id']}/tasks", json={"title": "Gizli görev"}, headers=headers
    ).json()

    outsider_headers, _ = register_user(client, full_name="Yabancı")
    chat_id = _link(client, outsider_headers)
    assert "bulunamadı" in _send(chat_id, f"/gorev {task['id']}")
    assert "bulunamadı" in _send(chat_id, f"/tamam {task['id']}")
    assert "projeniz yok" in _send(chat_id, f"/gorev {project['key']}-{task['number']}")
    assert "projeniz yok" in _send(chat_id, f"/yeni {project['key']} Sızma denemesi")
    assert client.get(f"/api/tasks/{task['id']}", headers=headers).json()["status"] == "todo"


def test_board_command(client, auth, project, bot):
    headers, _ = auth
    chat_id = _link(client, headers)
    key = project["key"]
    base = f"/api/projects/{project['id']}/tasks"

    def create(title: str, **extra) -> dict:
        response = client.post(base, json={"title": title, **extra}, headers=headers)
        assert response.status_code == 201, response.text
        return response.json()

    blocker = create("Altyapı <hazırlığı>", status="in_progress", priority="urgent")
    blocked = create("Bağımlı iş", status="todo")
    finished = create("Biten iş", status="done")
    response = client.post(
        f"/api/tasks/{blocked['id']}/dependencies",
        json={"blocked_by_task_id": blocker["id"]},
        headers=headers,
    )
    assert response.status_code in (200, 201), response.text

    board = _send(chat_id, f"/pano {key.lower()}")
    assert "<b>Devam ediyor</b> (1)" in board
    assert f"‼️ <b>{key}-{blocker['number']}</b> Altyapı &lt;hazırlığı&gt;" in board
    assert f"🔒 <b>{key}-{blocked['number']}</b>" in board
    # Tamamlananlar yalnızca sayı olarak görünür.
    assert "<b>Tamamlandı</b> (1)" in board
    assert f"<b>{key}-{finished['number']}</b>" not in board

    done_column = _send(chat_id, f"/pano {key} Tamam")
    assert f"<b>{key}-{finished['number']}</b>" in done_column
    assert f"<b>{key}-{blocker['number']}</b>" not in done_column

    for index in range(10):
        create(f"Backlog işi {index}", status="backlog")
    crowded = _send(chat_id, f"/pano {key}")
    assert "… ve 2 görev daha" in crowded
    assert f"/pano {key} backlog" in crowded
    assert "Backlog işi 9" in _send(chat_id, f"/pano {key} backlog")

    assert "Bilinmeyen durum" in _send(chat_id, f"/pano {key} uçuyor")
    assert "projeniz yok" in _send(chat_id, "/pano YOKYOK")


def test_board_permissions_and_summary(client, auth, project, bot):
    headers, _ = auth
    client.post(
        f"/api/projects/{project['id']}/tasks", json={"title": "Pano görevi"}, headers=headers
    )

    viewer_headers, viewer = register_user(client, full_name="Pano İzleyici")
    client.post(
        f"/api/projects/{project['id']}/members",
        json={"email": viewer["email"], "role": "viewer"},
        headers=headers,
    )
    viewer_chat = _link(client, viewer_headers)
    summary = _send(viewer_chat, "/pano")
    assert project["key"] in summary
    assert "Pano görevi" in _send(viewer_chat, f"/pano {project['key']}")

    outsider_headers, _ = register_user(client, full_name="Pano Yabancı")
    outsider_chat = _link(client, outsider_headers)
    assert "projeniz yok" in _send(outsider_chat, f"/pano {project['key']}")
    assert "Henüz bir projen yok" in _send(outsider_chat, "/pano")


def test_notification_delivery_cursor_and_mute(client, auth, project, bot):
    headers, _ = auth
    member_headers, member = register_user(client, full_name="Telegram Üye")
    client.post(
        f"/api/projects/{project['id']}/members",
        json={"email": member["email"], "role": "member"},
        headers=headers,
    )

    def assign(title: str) -> dict:
        response = client.post(
            f"/api/projects/{project['id']}/tasks",
            json={"title": title, "assignee_id": member["id"]},
            headers=headers,
        )
        assert response.status_code == 201, response.text
        return response.json()

    def pending_for(chat_id: int):
        with Session(engine) as session:
            return [item for item in pending_deliveries(session) if item.chat_id == chat_id]

    assign("Bağlanmadan önce")
    chat_id = _link(client, member_headers)
    assert pending_for(chat_id) == []  # eski bildirimler gönderilmez

    task = assign("Bağlandıktan sonra")
    pending = pending_for(chat_id)
    assert len(pending) == 1
    assert "Bağlandıktan sonra" in pending[0].text
    assert f"/gorev {project['key']}-{task['number']}" in pending[0].text

    with Session(engine) as session:
        mark_delivered(session, pending[0].link_id, pending[0].notification_id)
    assert pending_for(chat_id) == []

    # Sessize alınca teslim durur; açılınca biriken bildirimler toplu gönderilmez.
    assert (
        client.patch(
            "/api/telegram", json={"notifications_enabled": False}, headers=member_headers
        ).json()["notifications_enabled"]
        is False
    )
    assign("Sessizdeyken")
    assert pending_for(chat_id) == []
    assert "/bildirim_ac" in _send(chat_id, "/bildirim_kapat")
    _send(chat_id, "/bildirim_ac")
    assert pending_for(chat_id) == []
    assign("Tekrar açıkken")
    assert len(pending_for(chat_id)) == 1

    assert "Sessizdeyken" in _send(chat_id, "/bildirimler")
    _send(chat_id, "/okundu")
    assert (
        client.get("/api/notifications/unread-count", headers=member_headers).json()["count"] == 0
    )


def test_chat_moves_to_new_account_and_unlink(client, bot):
    first_headers, _ = register_user(client, full_name="Birinci")
    second_headers, _ = register_user(client, full_name="İkinci")

    chat_id = _link(client, first_headers)
    code = client.post("/api/telegram/link-code", headers=second_headers).json()["start_command"]
    assert "İkinci" in _send(chat_id, code)

    assert client.get("/api/telegram", headers=first_headers).json()["linked"] is False
    assert client.get("/api/telegram", headers=second_headers).json()["linked"] is True

    assert "kaldırıldı" in _send(chat_id, "/cikis")
    assert client.get("/api/telegram", headers=second_headers).json()["linked"] is False

    other_chat = _link(client, first_headers)
    assert client.delete("/api/telegram", headers=first_headers).status_code == 204
    assert "bağlı değil" in _send(other_chat, "/gorevler")


class _FakeClient:
    def __init__(self, error: TelegramApiError | None = None) -> None:
        self.error = error
        self.sent: list[tuple[int, str]] = []

    async def send_message(self, chat_id: int, text: str) -> None:
        if self.error:
            raise self.error
        self.sent.append((chat_id, text))


def test_runtime_delivery_and_blocked_chat(client, auth, project, bot):
    headers, _ = auth
    member_headers, member = register_user(client, full_name="Teslim Üye")
    client.post(
        f"/api/projects/{project['id']}/members",
        json={"email": member["email"], "role": "member"},
        headers=headers,
    )
    chat_id = _link(client, member_headers)

    def assign(title: str) -> None:
        client.post(
            f"/api/projects/{project['id']}/tasks",
            json={"title": title, "assignee_id": member["id"]},
            headers=headers,
        )

    assign("Gönderilecek")
    fake = _FakeClient()
    asyncio.run(runtime.deliver_pending(fake))
    assert any(chat == chat_id and "Gönderilecek" in text for chat, text in fake.sent)

    # Kullanıcı botu engellediyse bildirimler kapatılır.
    assign("Engellenmiş")
    blocked = _FakeClient(TelegramApiError("Forbidden: bot was blocked by the user", 403))
    asyncio.run(runtime.deliver_pending(blocked))
    assert (
        client.get("/api/telegram", headers=member_headers).json()["notifications_enabled"] is False
    )


def test_client_redacts_token():
    client = TelegramClient("123456:SECRET")
    try:
        assert client.redact("https://api.telegram.org/bot123456:SECRET/getMe") == (
            "https://api.telegram.org/bot***/getMe"
        )
    finally:
        asyncio.run(client.aclose())
