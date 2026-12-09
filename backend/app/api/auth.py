from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import (
    clear_session_cookie,
    client_key,
    create_token,
    current_user,
    hash_password,
    login_limiter,
    set_session_cookie,
    verify_password,
)
from app.models import FoodPreference, StudentProfile, User

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _strong(pw: str) -> str:
    if len(pw) < 10 or not any(c.isdigit() for c in pw) or not any(c.isalpha() for c in pw):
        raise ValueError("Use at least 10 characters with letters and numbers.")
    return pw


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(max_length=128)

    @field_validator("password")
    @classmethod
    def _pw(cls, v: str) -> str:
        return _strong(v)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class PasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(max_length=128)

    @field_validator("new_password")
    @classmethod
    def _pw(cls, v: str) -> str:
        return _strong(v)


def user_payload(user: User, db: Session) -> dict:
    profile = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
    pref = db.scalar(select(FoodPreference).where(FoodPreference.user_id == user.id))
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "first_name": user.full_name.split(" ")[0],
        "is_demo": user.is_demo,
        "role": "admin" if user.role == "admin" and not user.is_demo else "student",
        "onboarding_completed": bool(pref and pref.onboarding_completed),
        "profile": {
            "campus": profile.campus if profile else "SRMIST Kattankulathur",
            "hostel": profile.hostel if profile else None,
            "department": profile.department if profile else None,
            "year_of_study": profile.year_of_study if profile else None,
        },
    }


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    login_limiter.check(f"register:{client_key(request)}")
    email = body.email.lower()
    if db.scalar(select(func.count()).select_from(User).where(User.email == email)):
        raise AppError(409, "email_taken", "An account with this email already exists. Try signing in.")
    user = User(email=email, full_name=body.full_name.strip(), password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    db.add(StudentProfile(user_id=user.id))
    db.add(FoodPreference(user_id=user.id))
    db.commit()
    set_session_cookie(response, create_token(user.id, user.token_version))
    return {"user": user_payload(user, db)}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    login_limiter.check(f"login:{client_key(request)}")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not verify_password(body.password, user.password_hash if user else None) or user is None:
        raise AppError(401, "invalid_credentials", "That email and password do not match.")
    set_session_cookie(response, create_token(user.id, user.token_version))
    return {"user": user_payload(user, db)}


DEMO_EMAIL = "demo.student@example.com"


@router.post("/demo")
def demo_login(request: Request, response: Response, db: Session = Depends(get_db)):
    """Sign in to the seeded sample account without exposing its password to the browser."""
    if not get_settings().demo_login_enabled:
        raise AppError(404, "not_found", "Demo sign-in is not enabled on this server.")
    login_limiter.check(f"login:{client_key(request)}")
    user = db.scalar(select(User).where(User.email == DEMO_EMAIL, User.is_demo.is_(True)))
    if user is None:
        raise AppError(404, "demo_missing", "The demo account has not been seeded. Run: python -m app.seed")
    set_session_cookie(response, create_token(user.id, user.token_version))
    return {"user": user_payload(user, db)}


@router.post("/logout")
def logout(response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    # Bumping the version revokes this token and any other copies of it. The shared demo
    # account is exempt so one visitor logging out doesn't sign out every other demo session.
    if not user.is_demo:
        user.token_version += 1
        db.commit()
    clear_session_cookie(response)
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"user": user_payload(user, db)}


@router.post("/password")
def change_password(body: PasswordIn, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.is_demo:
        raise AppError(403, "demo_account", "The shared demo account's password can't be changed. Create your own account to try this.")
    if not verify_password(body.current_password, user.password_hash):
        raise AppError(400, "invalid_password", "Your current password is incorrect.")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    db.commit()
    set_session_cookie(response, create_token(user.id, user.token_version))
    return {"ok": True}
