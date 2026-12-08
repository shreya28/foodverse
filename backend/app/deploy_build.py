"""Vercel build step for the API: migrate the database and load the demo data once.

Runs only for production builds (VERCEL_ENV=production) so preview builds of other branches never
migrate the shared database. Connection strings stay inside Vercel: they are read from the build
environment and never printed.
"""

import os
import secrets
import sys
from pathlib import Path


def _db_url() -> str | None:
    # Migrations need a direct connection, not the transaction pooler.
    url = os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL")
    if not url:
        return None
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def main() -> None:
    if os.environ.get("VERCEL_ENV") != "production":
        print("deploy_build: not a production build; skipping migrations and seed.")
        return
    url = _db_url()
    if not url:
        sys.exit("deploy_build: DATABASE_URL is not set; connect the Neon database to this project.")

    from alembic import command
    from alembic.config import Config

    os.environ["ALEMBIC_DATABASE_URL"] = url
    cfg = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
    command.upgrade(cfg, "head")
    print("deploy_build: migrations at head.")

    from sqlalchemy import select

    from app.core import database
    from app.models import Restaurant, User
    from app.seed import DEMO_EMAIL, seed_catalogue, seed_demo_student

    database.configure(url)
    db = database.SessionLocal()
    try:
        if db.scalar(select(Restaurant).limit(1)) is None:
            seed_catalogue(db)
            print("deploy_build: seeded demo catalogue.")
        if db.scalar(select(User).where(User.email == DEMO_EMAIL)) is None:
            # Visitors use one-click demo sign-in, so nobody needs this password: make it unguessable.
            seed_demo_student(db, os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(32))
            print("deploy_build: seeded demo student.")
        db.commit()
    finally:
        db.close()
        database.get_engine().dispose()


if __name__ == "__main__":
    main()
