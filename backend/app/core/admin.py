"""Administrator access control and audit logging.

Only accounts with role "admin" pass `require_admin`. The shared demo account can never be an
administrator, whatever its role column says. Every administrative write calls `audit()`.
"""

import uuid

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import current_user


def require_admin(user=Depends(current_user)):
    if user.role != "admin" or user.is_demo:
        # 404 rather than 403, so the admin surface is not advertised to students.
        raise AppError(404, "not_found", "Not found.")
    return user


def audit(db: Session, actor_id: uuid.UUID | None, action: str, target: str = "", **details) -> None:
    from app.models import AdminAuditLog

    db.add(AdminAuditLog(actor_id=actor_id, action=action, target=target[:120], details=details))
