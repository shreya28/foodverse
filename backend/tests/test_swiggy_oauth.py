"""Swiggy MCP sign-in and token handling. Swiggy is never contacted: httpx is replaced with fakes."""

import base64
import hashlib
import threading
import time
import urllib.request
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.core.config import get_settings
from app.integrations import swiggy_mcp, swiggy_oauth as auth

META = {
    "authorization_endpoint": "https://mcp.example/auth/authorize",
    "token_endpoint": "https://mcp.example/auth/token",
    "registration_endpoint": "https://mcp.example/auth/register",
}


@pytest.fixture
def token_file(tmp_path, monkeypatch):
    path = tmp_path / "tok.json"
    monkeypatch.setenv("SWIGGY_MCP_TOKEN_FILE", str(path))
    monkeypatch.delenv("SWIGGY_MCP_ACCESS_TOKEN", raising=False)
    get_settings.cache_clear()
    yield path
    get_settings.cache_clear()


def _resp(status: int, body: dict, headers: dict | None = None) -> httpx.Response:
    return httpx.Response(status, json=body, headers=headers, request=httpx.Request("POST", "https://mcp.example"))


def test_pkce_challenge_is_s256_of_the_verifier():
    verifier, challenge = auth.pkce_pair()
    assert 43 <= len(verifier) <= 128
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    assert challenge == expected


def test_authorize_url_carries_pkce_state_and_exact_redirect():
    url = auth.authorize_url(META, "cid", "http://localhost:8765/callback", "chal", "st")
    q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
    assert q == {"response_type": "code", "client_id": "cid", "redirect_uri": "http://localhost:8765/callback",
                 "code_challenge": "chal", "code_challenge_method": "S256", "state": "st", "scope": "mcp:tools"}


def test_registration_and_token_exchange(monkeypatch, token_file):
    calls = []

    def fake_post(url, json=None, **kw):
        calls.append((url, json))
        if url == META["registration_endpoint"]:
            assert json["token_endpoint_auth_method"] == "none" and json["redirect_uris"] == ["http://localhost:1/callback"]
            return _resp(201, {"client_id": "cid-1"})
        assert json["grant_type"] == "authorization_code" and json["code_verifier"] == "ver"
        return _resp(200, {"access_token": "AT", "refresh_token": "RT", "expires_in": 432000})

    monkeypatch.setattr(auth.httpx, "post", fake_post)
    cid = auth.register_client(META, "http://localhost:1/callback")
    t = auth.exchange_code(META, "code", "ver", cid, "http://localhost:1/callback")
    auth.save_tokens(t)
    loaded = auth.load_tokens()
    assert loaded.access_token == "AT" and loaded.client_id == "cid-1" and not loaded.expiring()
    assert token_file.is_file() and "AT" in token_file.read_text()


def test_registration_refusal_is_reported(monkeypatch, token_file):
    monkeypatch.setattr(auth.httpx, "post", lambda *a, **k: _resp(400, {"error": "invalid_redirect_uri"}))
    with pytest.raises(auth.SwiggyAuthError, match="invalid_redirect_uri"):
        auth.register_client(META, "http://localhost:1/callback")


def test_env_token_wins_and_expiring_tokens_refresh(monkeypatch, token_file):
    auth.save_tokens(auth.TokenSet("OLD", "RT", time.time() + 10, "cid", "http://localhost:1/callback"))
    monkeypatch.setattr(auth, "metadata", lambda: META)
    monkeypatch.setattr(auth.httpx, "post", lambda url, json=None, **k: _resp(
        200, {"access_token": "NEW", "refresh_token": "RT2", "expires_in": 2592000}))
    assert auth.current_access_token() == "NEW"  # within 60 s of expiry -> refreshed
    assert auth.load_tokens().refresh_token == "RT2"  # rotated refresh token persisted
    monkeypatch.setenv("SWIGGY_MCP_ACCESS_TOKEN", "ENV")
    get_settings.cache_clear()
    assert auth.current_access_token() == "ENV"


def test_failed_refresh_means_no_token(monkeypatch, token_file):
    auth.save_tokens(auth.TokenSet("OLD", "RT", time.time() - 1, "cid", "http://localhost:1/callback"))
    monkeypatch.setattr(auth, "metadata", lambda: META)
    monkeypatch.setattr(auth.httpx, "post", lambda *a, **k: _resp(400, {"error": "invalid_grant"}))
    assert auth.current_access_token() is None


def test_client_refreshes_once_on_401(monkeypatch, token_file):
    auth.save_tokens(auth.TokenSet("STALE", "RT", time.time() + 3600, "cid", "http://localhost:1/callback"))
    monkeypatch.setattr(auth, "force_refresh", lambda: "FRESH")
    seen = []

    def fake_post(url, json=None, headers=None, **kw):
        seen.append(headers["Authorization"])
        if headers["Authorization"] == "Bearer STALE":
            return _resp(401, {})
        return _resp(200, {"jsonrpc": "2.0", "id": json.get("id"), "result": {"tools": []}})

    monkeypatch.setattr(swiggy_mcp.httpx, "post", fake_post)
    c = swiggy_mcp.SwiggyMcpClient(force=True)
    assert c._rpc("food", "tools/list", {}) == {"tools": []}
    assert seen == ["Bearer STALE", "Bearer FRESH"]


def test_mcp_mode_needs_a_token(monkeypatch, token_file):
    monkeypatch.setenv("DATA_MODE", "mcp")
    get_settings.cache_clear()
    assert get_settings().mcp_enabled is False
    auth.save_tokens(auth.TokenSet("AT", None, time.time() + 3600, "cid", "x"))
    assert get_settings().mcp_enabled is True


def test_callback_rejects_a_mismatched_state():
    from http.server import HTTPServer

    from app.mcp_login import _Callback

    _Callback.expected_state, _Callback.result = "good", {}
    _Callback.done.clear()
    srv = HTTPServer(("127.0.0.1", 0), _Callback)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/callback?code=abc&state=evil", timeout=5).read()
        assert _Callback.result == {"error": "state_mismatch"}
        _Callback.done.clear()
        urllib.request.urlopen(f"http://127.0.0.1:{port}/callback?code=abc&state=good", timeout=5).read()
        assert _Callback.result == {"code": "abc"}
    finally:
        srv.shutdown()


def test_token_file_lives_outside_the_repository():
    from pathlib import Path

    from app.core.config import Settings

    default = Path(Settings.model_fields["swiggy_mcp_token_file"].default).expanduser().resolve()
    repo = Path(__file__).resolve().parents[2]
    assert repo not in default.parents
