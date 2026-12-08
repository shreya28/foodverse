from collections.abc import Iterator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


_engine: Engine | None = None
_factory: sessionmaker[Session] | None = None


def configure(url: str | None = None) -> Engine:
    """(Re)bind the engine. Tests call this with the test database URL."""
    global _engine, _factory
    if _engine is not None:
        _engine.dispose()
    s = get_settings()
    if s.serverless:
        # Short-lived function instances: let the provider's pooler (e.g. Neon PgBouncer) hold
        # connections, and turn off server-side prepared statements, which transaction pooling can break.
        _engine = create_engine(url or s.database_url, poolclass=NullPool, connect_args={"prepare_threshold": None})
    else:
        _engine = create_engine(url or s.database_url, pool_pre_ping=True)
    _factory = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
    return _engine


def get_engine() -> Engine:
    return _engine or configure()


def SessionLocal() -> Session:  # noqa: N802 - reads like a class at call sites
    if _factory is None:
        configure()
    assert _factory is not None
    return _factory()


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
