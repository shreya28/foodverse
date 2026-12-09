"""Liveness and readiness probes (also served under /api/v1 so the site's /api proxy reaches them)."""

from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import get_engine

router = APIRouter(tags=["health"])


@lru_cache
def _alembic_head() -> str | None:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    ini = Path(__file__).resolve().parents[3] / "alembic.ini"
    return ScriptDirectory.from_config(Config(str(ini))).get_current_head()


def _ready() -> tuple[bool, dict]:
    checks: dict[str, str] = {}
    try:
        with get_engine().connect() as conn:
            conn.execute(text("select 1"))
            checks["database"] = "ok"
            has_vector = conn.execute(text("select count(*) from pg_extension where extname = 'vector'")).scalar()
            checks["pgvector"] = "ok" if has_vector else "missing"
            current = conn.execute(text("select version_num from alembic_version")).scalar()
            checks["migrations"] = "ok" if current == _alembic_head() else "pending"
    except Exception as exc:  # report the failing dependency, never connection strings
        checks.setdefault("database", f"error: {type(exc).__name__}")
    ok = all(v == "ok" for v in checks.values())
    return ok, checks


for prefix in ("", "/api/v1"):

    @router.get(f"{prefix}/health/live", include_in_schema=prefix == "")
    def live():
        """The process is up. Does not touch the database."""
        return {"status": "live"}

    @router.get(f"{prefix}/health/ready", include_in_schema=prefix == "")
    def ready():
        """Dependencies are usable: database reachable, pgvector installed, migrations at head."""
        ok, checks = _ready()
        return JSONResponse(status_code=200 if ok else 503, content={"status": "ready" if ok else "not_ready", "checks": checks})

    @router.get(f"{prefix}/health", include_in_schema=prefix == "")
    def health():
        ok, checks = _ready()
        s = get_settings()
        return JSONResponse(
            status_code=200 if ok else 503,
            content={"status": "ok" if ok else "degraded", "checks": checks, "data_mode": s.data_mode, "environment": s.environment},
        )
