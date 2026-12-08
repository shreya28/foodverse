from tests.conftest import PASSWORD, register


def test_register_sets_httponly_cookie_and_me_works(anon):
    user = register(anon, "Priya Nair")
    assert user["first_name"] == "Priya"
    assert user["onboarding_completed"] is False
    cookie = anon.cookies.get("fv_session")
    assert cookie
    me = anon.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == user["email"]


def test_password_is_hashed_never_returned(anon, test_database):
    user = register(anon)
    from sqlalchemy import text

    with test_database.connect() as conn:
        stored = conn.execute(text("select password_hash from users where email = :e"), {"e": user["email"]}).scalar_one()
    assert stored != PASSWORD and stored.startswith("$argon2")
    assert "password" not in str(anon.get("/api/auth/me").json()).lower()


def test_weak_password_rejected(anon):
    r = anon.post("/api/auth/register", json={"full_name": "A B", "email": "weak@example.com", "password": "short"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_duplicate_email_rejected(anon):
    user = register(anon)
    r = anon.post("/api/auth/register", json={"full_name": "Again", "email": user["email"].upper(), "password": PASSWORD})
    assert r.status_code == 409


def test_login_wrong_password_is_generic(anon):
    user = register(anon)
    anon.cookies.clear()
    r = anon.post("/api/auth/login", json={"email": user["email"], "password": "Wrong-password-99"})
    assert r.status_code == 401
    r2 = anon.post("/api/auth/login", json={"email": "nobody@example.com", "password": "Wrong-password-99"})
    assert r2.status_code == 401
    assert r.json()["error"]["message"] == r2.json()["error"]["message"]


def test_login_rate_limited(anon):
    for _ in range(10):
        anon.post("/api/auth/login", json={"email": "nobody@example.com", "password": "x"})
    r = anon.post("/api/auth/login", json={"email": "nobody@example.com", "password": "x"})
    assert r.status_code == 429


def test_protected_routes_require_session(anon):
    for path in ["/api/dashboard", "/api/pocket/summary", "/api/food-dna", "/api/crave/conversations", "/api/last-call/listings"]:
        assert anon.get(path).status_code == 401, path


def test_logout_revokes_token(client):
    token = client.cookies.get("fv_session")
    assert client.post("/api/auth/logout").status_code == 200
    client.cookies.clear()
    client.cookies.set("fv_session", token)  # replay the old token
    assert client.get("/api/auth/me").status_code == 401


def test_password_change_revokes_old_sessions(client):
    old = client.cookies.get("fv_session")
    r = client.post("/api/auth/password", json={"current_password": PASSWORD, "new_password": "Another-good-pass-7"})
    assert r.status_code == 200
    assert client.get("/api/auth/me").status_code == 200  # new cookie issued
    client.cookies.clear()
    client.cookies.set("fv_session", old)
    assert client.get("/api/auth/me").status_code == 401


def test_tampered_token_rejected(anon):
    anon.cookies.set("fv_session", "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4In0.bad")
    assert anon.get("/api/auth/me").status_code == 401


def test_foreign_origin_blocked_for_writes(client):
    r = client.post("/api/crave/conversations", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "bad_origin"


def test_demo_account_password_cannot_be_changed(anon, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "demo_login_enabled", True)
    assert anon.post("/api/auth/demo").status_code == 200
    r = anon.post("/api/auth/password", json={"current_password": "Demo-password-for-tests-1", "new_password": "Hijacked-pass-123"})
    assert r.status_code == 403


def test_demo_login_can_be_disabled(anon, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "demo_login_enabled", False)
    assert anon.post("/api/auth/demo").status_code == 404


def _req(headers: dict[str, str], host: str = "10.0.0.1"):
    from starlette.requests import Request

    scope = {"type": "http", "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()], "client": (host, 1234)}
    return Request(scope)


def test_client_key_ignores_forwarded_headers_off_vercel(monkeypatch):
    from app.core.security import client_key

    monkeypatch.delenv("VERCEL", raising=False)
    assert client_key(_req({"x-vercel-forwarded-for": "203.0.113.7", "x-forwarded-for": "203.0.113.7"})) == "10.0.0.1"


def test_client_key_uses_vercel_client_ip_on_vercel(monkeypatch):
    from app.core.security import client_key

    monkeypatch.setenv("VERCEL", "1")
    assert client_key(_req({"x-vercel-forwarded-for": "198.51.100.4, 10.1.1.1"})) == "198.51.100.4"
    assert client_key(_req({})) == "10.0.0.1"  # header missing: fall back to the socket address
