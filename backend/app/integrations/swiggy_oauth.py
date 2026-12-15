"""Swiggy MCP sign-in: OAuth 2.1 + PKCE with Dynamic Client Registration, for local development.

Source: https://mcp.swiggy.com/builders/docs/start/authenticate/ and the server's
/.well-known/oauth-authorization-server metadata (read 2026-12-15).

  * The user signs in on Swiggy's own page (phone + OTP). FoodVerse never sees the phone number
    or the OTP; it only receives an authorization code on its redirect URI.
  * Clients register themselves (RFC 7591) at the registration endpoint; no client secret.
  * Access tokens last 5 days and can be refreshed (grant_type=refresh_token); each refresh
    rotates the refresh token.

Tokens are stored in a JSON file OUTSIDE the repository (default ~/.foodverse/swiggy_mcp_token.json,
override with SWIGGY_MCP_TOKEN_FILE), never logged and never printed. An explicit
SWIGGY_MCP_ACCESS_TOKEN environment variable takes precedence (e.g. on a server).
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import secrets
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings

log = logging.getLogger("foodverse.mcp.auth")

SCOPE = "mcp:tools"
CLIENT_NAME = "FoodVerse (student concept, local development)"


class SwiggyAuthError(Exception):
    pass


@dataclass
class TokenSet:
    access_token: str
    refresh_token: str | None
    expires_at: float
    client_id: str
    redirect_uri: str

    def expiring(self, within_seconds: int = 60) -> bool:
        return time.time() >= self.expires_at - within_seconds


# ------------------------------------------------------------------ storage


def token_path() -> Path:
    return Path(get_settings().swiggy_mcp_token_file).expanduser()


def load_tokens() -> TokenSet | None:
    p = token_path()
    if not p.is_file():
        return None
    try:
        return TokenSet(**json.loads(p.read_text(encoding="utf-8")))
    except (ValueError, TypeError):
        log.warning("Ignoring an unreadable Swiggy token file")
        return None


def save_tokens(t: TokenSet) -> None:
    p = token_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(t)), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)  # owner-only where the OS supports it
    except OSError:
        pass
    tmp.replace(p)


def delete_tokens() -> bool:
    p = token_path()
    if p.is_file():
        p.unlink()
        return True
    return False


# ------------------------------------------------------------------ protocol


def pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def _base() -> str:
    return get_settings().swiggy_mcp_base_url.rstrip("/")


def _timeout() -> float:
    # Sign-in is interactive and rare; allow for a slow first connection.
    return max(get_settings().swiggy_mcp_timeout_seconds, 20.0)


HEADERS = {"User-Agent": "FoodVerse-concept/0.1 (student prototype; local development)"}


def metadata() -> dict:
    try:
        r = httpx.get(f"{_base()}/.well-known/oauth-authorization-server", headers=HEADERS, timeout=_timeout())
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise SwiggyAuthError(f"Couldn't read Swiggy's OAuth metadata ({type(exc).__name__}).") from exc


def register_client(meta: dict, redirect_uri: str) -> str:
    body = {
        "client_name": CLIENT_NAME,
        "redirect_uris": [redirect_uri],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
        "scope": SCOPE,
    }
    try:
        r = httpx.post(meta["registration_endpoint"], json=body, headers=HEADERS, timeout=_timeout())
    except httpx.HTTPError as exc:
        raise SwiggyAuthError(f"Client registration failed ({type(exc).__name__}).") from exc
    if r.status_code >= 400:
        raise SwiggyAuthError(f"Swiggy refused the client registration (HTTP {r.status_code}): {_oauth_error(r)}")
    client_id = r.json().get("client_id")
    if not client_id:
        raise SwiggyAuthError("Client registration returned no client_id.")
    return client_id


def authorize_url(meta: dict, client_id: str, redirect_uri: str, challenge: str, state: str) -> str:
    q = {"response_type": "code", "client_id": client_id, "redirect_uri": redirect_uri, "code_challenge": challenge,
         "code_challenge_method": "S256", "state": state, "scope": SCOPE}
    return f"{meta['authorization_endpoint']}?{urlencode(q)}"


def _oauth_error(r: httpx.Response) -> str:
    try:
        j = r.json()
        return str(j.get("error_description") or j.get("error") or "no details")[:200]
    except ValueError:
        return "no details"


def _token_request(meta: dict, body: dict, client_id: str, redirect_uri: str) -> TokenSet:
    try:
        r = httpx.post(meta["token_endpoint"], json=body, headers=HEADERS, timeout=_timeout())
    except httpx.HTTPError as exc:
        raise SwiggyAuthError(f"Token request failed ({type(exc).__name__}).") from exc
    if r.status_code >= 400:
        raise SwiggyAuthError(f"Swiggy refused the token request (HTTP {r.status_code}): {_oauth_error(r)}")
    j = r.json()
    if not j.get("access_token"):
        raise SwiggyAuthError("Token response had no access_token.")
    return TokenSet(access_token=j["access_token"], refresh_token=j.get("refresh_token"),
                    expires_at=time.time() + float(j.get("expires_in", 0)), client_id=client_id, redirect_uri=redirect_uri)


def exchange_code(meta: dict, code: str, verifier: str, client_id: str, redirect_uri: str) -> TokenSet:
    return _token_request(meta, {"grant_type": "authorization_code", "code": code, "code_verifier": verifier,
                                 "redirect_uri": redirect_uri, "client_id": client_id}, client_id, redirect_uri)


def refresh(t: TokenSet) -> TokenSet:
    if not t.refresh_token:
        raise SwiggyAuthError("No refresh token; sign in again with `python -m app.mcp_login`.")
    return _token_request(metadata(), {"grant_type": "refresh_token", "refresh_token": t.refresh_token},
                          t.client_id, t.redirect_uri)


def current_access_token() -> str | None:
    """The token to use right now: the env override, else the stored token (refreshed when near expiry)."""
    env = get_settings().swiggy_mcp_access_token
    if env:
        return env
    t = load_tokens()
    if t is None:
        return None
    if t.expiring():
        try:
            t = refresh(t)
            save_tokens(t)
        except SwiggyAuthError as exc:
            log.info("Swiggy token refresh failed: %s", exc)
            return None
    return t.access_token


def force_refresh() -> str | None:
    """After a 401: refresh the stored token once. Returns the new token, or None."""
    if get_settings().swiggy_mcp_access_token:
        return None  # an env token can't be refreshed here
    t = load_tokens()
    if t is None:
        return None
    try:
        t = refresh(t)
    except SwiggyAuthError as exc:
        log.info("Swiggy token refresh failed: %s", exc)
        return None
    save_tokens(t)
    return t.access_token


def logout() -> None:
    t = load_tokens()
    if t is not None:
        try:
            httpx.post(f"{_base()}/auth/logout", headers={"Authorization": f"Bearer {t.access_token}"}, timeout=_timeout())
        except httpx.HTTPError:
            pass  # still delete locally
    delete_tokens()
