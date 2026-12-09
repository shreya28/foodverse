"""Test fixtures. Tests run against TEST_DATABASE_URL (a separate database), never the dev one."""

import uuid

import pytest
from fastapi.testclient import TestClient

import app.models  # noqa: F401  (registers every table on Base.metadata before drop/create)
from app.core import database
from app.core.config import get_settings
from app.core.database import Base
from app.core.security import chat_limiter, login_limiter

PASSWORD = "Correct-horse-42"


@pytest.fixture(scope="session", autouse=True)
def test_database():
    s = get_settings()
    if not s.test_database_url:
        pytest.skip("TEST_DATABASE_URL is not set; see backend/.env.example")
    if s.test_database_url == s.database_url:
        pytest.exit("TEST_DATABASE_URL must differ from DATABASE_URL: tests wipe the database.")
    engine = database.configure(s.test_database_url)
    from sqlalchemy import text

    from app.models.data import SCHEMAS

    with engine.begin() as conn:
        conn.execute(text("create extension if not exists vector"))
        for schema in SCHEMAS:
            conn.execute(text(f"create schema if not exists {schema}"))
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    from app.seed import seed_catalogue, seed_demo_student

    db = database.SessionLocal()
    seed_catalogue(db)
    seed_demo_student(db, "Demo-password-for-tests-1")
    db.commit()
    db.close()
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def _reset_limits():
    login_limiter.reset()
    chat_limiter.reset()


@pytest.fixture
def anon():
    from app.main import app

    with TestClient(app) as c:
        yield c


def register(client: TestClient, name: str = "Test Student") -> dict:
    email = f"student-{uuid.uuid4().hex[:10]}@example.com"
    r = client.post("/api/auth/register", json={"full_name": name, "email": email, "password": PASSWORD})
    assert r.status_code == 201, r.text
    return {"email": email, **r.json()["user"]}


@pytest.fixture
def client():
    """A freshly registered student with their own session cookie."""
    from app.main import app

    with TestClient(app) as c:
        c.user = register(c)  # type: ignore[attr-defined]
        yield c


@pytest.fixture
def student_with_dna(client):
    """Student with a completed Food DNA: vegetarian, peanut allergy, likes spicy south Indian."""
    r = client.put(
        "/api/food-dna",
        json={
            "cuisines": ["south_indian", "chinese"],
            "categories": ["meal", "snack"],
            "diet_type": "vegetarian",
            "allergies": ["peanut"],
            "dislikes": ["mushroom"],
            "spice_level": 4,
            "budget_min": 50,
            "budget_max": 180,
            "meal_slots": ["lunch", "late_night"],
            "nutrition_priority": "balanced",
            "onboarding_completed": True,
        },
    )
    assert r.status_code == 200, r.text
    return client


@pytest.fixture
def admin_client():
    """A registered account promoted to admin directly in the database (as `app.cli create-admin` does)."""
    from sqlalchemy import update

    from app.main import app
    from app.models import User

    with TestClient(app) as c:
        c.user = register(c, "Test Admin")  # type: ignore[attr-defined]
        db = database.SessionLocal()
        db.execute(update(User).where(User.email == c.user["email"]).values(role="admin"))  # type: ignore[attr-defined]
        db.commit()
        db.close()
        yield c
