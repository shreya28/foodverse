"""Operator commands.

  python -m app.cli create-admin      # reads ADMIN_EMAIL and ADMIN_PASSWORD from the environment
  python -m app.cli run <pipeline>    # run one pipeline now
  python -m app.cli pipelines         # list registered pipelines

Credentials are read from environment variables, never from arguments (which end up in shell history).
"""

import os
import sys

from sqlalchemy import select


def create_admin() -> None:
    from app.core import database
    from app.core.admin import audit
    from app.core.security import hash_password
    from app.models import FoodPreference, StudentProfile, User

    email = (os.environ.get("ADMIN_EMAIL") or "").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD") or ""
    if not email or len(password) < 12:
        sys.exit("Set ADMIN_EMAIL and ADMIN_PASSWORD (at least 12 characters) in the environment.")
    db = database.SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, full_name="FoodVerse Admin", password_hash=hash_password(password), role="admin")
            db.add(user)
            db.flush()
            db.add(StudentProfile(user_id=user.id))
            db.add(FoodPreference(user_id=user.id))
            action = "admin.created"
        else:
            if user.is_demo:
                sys.exit("The demo account cannot be an administrator.")
            user.role, user.password_hash = "admin", hash_password(password)
            user.token_version += 1
            action = "admin.promoted"
        audit(db, None, action, target=str(user.id), via="cli")
        db.commit()
        print(f"{action}: {email}")
    finally:
        db.close()


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "create-admin":
        create_admin()
    elif cmd == "run" and len(sys.argv) > 2:
        from app.tasks.runner import run_pipeline

        print(run_pipeline(sys.argv[2], "cli"))
    elif cmd == "pipelines":
        from app.tasks.registry import PIPELINES, load_all

        load_all()
        for p in PIPELINES.values():
            print(f"{p.name:32} every {p.every_minutes or '-':>5} min  {p.description}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
