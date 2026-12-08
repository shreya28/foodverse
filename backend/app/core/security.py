import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError

if TYPE_CHECKING:
    from app.models import User

_hasher = PasswordHasher()
# Verifying against a dummy hash keeps response time similar when the account does not exist.
_DUMMY_HASH = _hasher.hash("timing-equaliser-not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        ok = _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False
    return ok and password_hash is not None


def create_token(user_id: uuid.UUID, token_version: int) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "ver": token_version, "iat": now, "exp": now + timedelta(hours=s.jwt_expiry_hours)}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def set_session_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(
        s.cookie_name, token, max_age=s.jwt_expiry_hours * 3600,
        httponly=True, secure=s.cookie_secure, samesite="lax", path="/",
    )


def clear_session_cookie(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(s.cookie_name, path="/", httponly=True, secure=s.cookie_secure, samesite="lax")


def current_user(request: Request, db: Session = Depends(get_db)) -> "User":
    from app.models import User

    s = get_settings()
    expired = AppError(401, "unauthenticated", "Your session has ended. Please sign in again.")
    token = request.cookies.get(s.cookie_name)
    if not token:
        raise AppError(401, "unauthenticated", "Please sign in to continue.")
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=["HS256"])
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise expired from None
    user = db.get(User, user_id)
    # token_version lets sign-out and password changes revoke every token issued before them.
    if user is None or payload.get("ver") != user.token_version:
        raise expired
    return user


class RateLimiter:
    """In-memory sliding window. Replace with a shared store (e.g. Redis) when running several instances."""

    def __init__(self, limit: int, window_seconds: int):
        self.limit, self.window = limit, window_seconds
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            raise AppError(429, "rate_limited", "Too many attempts. Please wait a minute and try again.")
        q.append(now)

    def reset(self) -> None:
        self.hits.clear()


login_limiter = RateLimiter(limit=10, window_seconds=60)
chat_limiter = RateLimiter(limit=30, window_seconds=60)


def client_key(request: Request) -> str:
    """The visitor's IP for rate limiting.

    On Vercel, the edge overwrites x-vercel-forwarded-for with the real client address (visitor-supplied
    values are discarded), and it survives the site's /api rewrite. Checked on the live deployment:
    direct and proxied requests carry the same address, and a forged X-Forwarded-For is ignored.
    Elsewhere forwarded headers are not trusted, because anyone can send them.
    """
    if get_settings().serverless:
        forwarded = (request.headers.get("x-vercel-forwarded-for") or "").split(",")[0].strip()
        if forwarded:
            return forwarded
    return request.client.host if request.client else "unknown"
