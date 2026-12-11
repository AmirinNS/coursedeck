"""Auth capability checks: register, login, logout, CSRF, rate limiting."""

import pytest

import coursedeck
from coursedeck import limiter

EMAIL = "user@example.com"
PASSWORD = "password123"
REGISTER = {"email": EMAIL, "password": PASSWORD, "password_confirm": PASSWORD}


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "env": "testing"}


def test_register_login_logout_flow(client):
    response = client.post("/register", data=REGISTER)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")
    assert EMAIL.encode() in client.get("/").data

    assert client.get("/logout").status_code == 302
    response = client.post("/login", data={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")


def test_wrong_password_is_rejected(client):
    client.post("/register", data=REGISTER)
    client.get("/logout")
    response = client.post("/login", data={"email": EMAIL, "password": "wrong-password"})
    assert response.status_code == 200
    assert b"Invalid email or password." in response.data


def test_duplicate_email_is_rejected(client):
    client.post("/register", data=REGISTER)
    client.get("/logout")
    response = client.post("/register", data=REGISTER)
    assert response.status_code == 200
    assert b"already registered" in response.data


def test_mismatched_confirmation_is_rejected(client, db):
    response = client.post(
        "/register",
        data={"email": EMAIL, "password": PASSWORD, "password_confirm": "password124"},
    )
    assert response.status_code == 200
    assert b"Passwords do not match." in response.data
    assert db.users.count_documents({}) == 0


def test_missing_confirmation_is_rejected(client, db):
    response = client.post("/register", data={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200
    assert b"Passwords do not match." in response.data
    assert db.users.count_documents({}) == 0


def test_auth_pages_offer_a_reveal_toggle(client):
    for path in ("/register", "/login"):
        assert b"data-reveal-password" in client.get(path).data
    assert b'name="password_confirm"' in client.get("/register").data


def test_short_password_is_rejected(client):
    response = client.post(
        "/register",
        data={"email": EMAIL, "password": "short", "password_confirm": "short"},
    )
    assert response.status_code == 200
    assert b"at least 8 characters" in response.data


def test_login_required_route_redirects_to_login(client):
    response = client.get("/logout")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_open_redirect_in_next_is_ignored(client):
    client.post("/register", data=REGISTER)
    client.get("/logout")
    response = client.post(
        "/login?next=https://evil.example.com/steal",
        data={"email": EMAIL, "password": PASSWORD},
    )
    assert response.headers["Location"].endswith("/")


@pytest.mark.parametrize(
    "target", ["//evil.example.com", "/\\evil.example.com", "\\\\evil.example.com"]
)
def test_backslash_and_protocol_relative_next_is_ignored(client, target):
    client.post("/register", data=REGISTER)
    client.get("/logout")
    response = client.post(
        "/login", query_string={"next": target},
        data={"email": EMAIL, "password": PASSWORD},
    )
    assert response.headers["Location"].endswith("/")


def test_csrf_token_is_required_for_post(app):
    app.config["WTF_CSRF_ENABLED"] = True
    try:
        with app.test_client() as csrf_client:
            response = csrf_client.post(
                "/login", data={"email": EMAIL, "password": PASSWORD}
            )
            assert response.status_code == 400
            assert b'name="csrf_token"' in csrf_client.get("/login").data
    finally:
        app.config["WTF_CSRF_ENABLED"] = False


def test_login_is_rate_limited(client):
    client.post("/register", data=REGISTER)
    client.get("/logout")
    original_enabled = limiter.enabled
    limiter.enabled = True
    try:
        statuses = [
            client.post("/login", data={"email": EMAIL, "password": "nope"}).status_code
            for _ in range(12)
        ]
    finally:
        limiter.enabled = original_enabled
    assert 429 in statuses


def test_navbar_shows_auth_state(logged_in_client):
    response = logged_in_client.get("/")
    assert EMAIL.encode() in response.data
    assert b">Log out<" in response.data


def test_navbar_shows_guest_state(client):
    assert b">Sign in<" in client.get("/").data
    assert b">Register<" in client.get("/login").data


def test_registration_can_be_closed(client, monkeypatch):
    monkeypatch.setattr(coursedeck.config, "REGISTRATION_OPEN", False)
    assert client.get("/register").status_code == 404
    assert client.post("/register", data=REGISTER).status_code == 404
