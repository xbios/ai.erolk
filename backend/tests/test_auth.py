"""Kimlik doğrulama ve yetkilendirme testleri."""

from tests.conftest import register_user


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_register_login_and_me(client):
    headers, user = register_user(client, email="login-test@test.dev", full_name="Giriş Testi")
    assert user["email"] == "login-test@test.dev"

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["full_name"] == "Giriş Testi"

    login = client.post(
        "/api/auth/login", json={"email": "login-test@test.dev", "password": "test1234"}
    )
    assert login.status_code == 200
    assert login.json()["token_type"] == "bearer"
    assert login.json()["user"]["id"] == user["id"]

    wrong = client.post(
        "/api/auth/login", json={"email": "login-test@test.dev", "password": "yanlis-parola"}
    )
    assert wrong.status_code == 401


def test_duplicate_email_is_rejected(client):
    register_user(client, email="duplicate@test.dev")
    response = client.post(
        "/api/auth/register",
        json={"email": "duplicate@test.dev", "password": "test1234", "full_name": "Kopya"},
    )
    assert response.status_code == 409


def test_short_password_is_rejected(client):
    response = client.post(
        "/api/auth/register",
        json={"email": "short@test.dev", "password": "123", "full_name": "Kısa"},
    )
    assert response.status_code == 422


def test_protected_routes_require_token(client):
    assert client.get("/api/projects").status_code == 401
    assert (
        client.get("/api/projects", headers={"Authorization": "Bearer gecersiz"}).status_code == 401
    )
