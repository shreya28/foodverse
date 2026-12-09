from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session


@dataclass(frozen=True)
class Pipeline:
    name: str
    description: str
    fn: Callable[[Session], dict]
    every_minutes: int | None  # None: runs only when triggered
    max_attempts: int = 3
    stage: str = "processing"  # ingestion | processing | ml | monitoring | rag


PIPELINES: dict[str, Pipeline] = {}


def pipeline(name: str, description: str, every_minutes: int | None = None, max_attempts: int = 3, stage: str = "processing"):
    """Register a function `fn(db) -> stats dict` as a named pipeline."""

    def deco(fn: Callable[[Session], dict]):
        PIPELINES[name] = Pipeline(name, description, fn, every_minutes, max_attempts, stage)
        return fn

    return deco


def load_all() -> None:
    """Import every module that registers pipelines (kept here so callers need one import)."""
    import app.tasks.builtin  # noqa: F401
