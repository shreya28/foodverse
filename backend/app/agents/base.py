"""Agent framework: declared permissions, a scoped tool gateway, timeouts and retries.

Permission boundary
  * Every agent declares the permissions it needs. Tools check them on every call.
  * Tools act ONLY for the student who made the request: no tool takes a user id, so an agent
    cannot read or change another student's data.
  * There is no SQL, shell, HTTP or infrastructure tool. Agents can read the catalogue, the
    requesting student's own profile, budget and history, and search the knowledge base.
  * The only write an agent can make is to PROPOSE an action (e.g. log an expense). Proposals
    run only after the student confirms them; agents never purchase, book or reserve.

Timeouts are cooperative: the work is synchronous database code, so a step that overruns its
budget has its result discarded and is reported as timed_out; the orchestrator carries on.
"""

import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from sqlalchemy.orm import Session


class Permission(StrEnum):
    READ_CATALOGUE = "read_catalogue"
    READ_OWN_PROFILE = "read_own_profile"  # Food DNA and learned preferences
    READ_OWN_BUDGET = "read_own_budget"
    READ_OWN_HISTORY = "read_own_history"
    SEARCH_KNOWLEDGE = "search_knowledge"
    PROPOSE_ACTION = "propose_action"
    READ_LIVE_SWIGGY = "read_live_swiggy"  # read-only Swiggy MCP search around campus


class PermissionDenied(Exception):
    pass


@dataclass
class AgentContext:
    db: Session
    user: object  # the authenticated student (never another user)
    task_id: uuid.UUID
    message: str
    now: datetime
    request: dict  # parsed request: stated budget, minutes available, intents
    results: dict = field(default_factory=dict)  # outputs of earlier agents, by agent name


class Tools:
    """The only way an agent touches data. Scoped to ctx.user; every call is permission-checked
    and recorded in the step trace."""

    def __init__(self, ctx: AgentContext, granted: frozenset[Permission]):
        self._ctx, self._granted, self.calls = ctx, granted, []

    def _need(self, p: Permission, name: str) -> None:
        if p not in self._granted:
            raise PermissionDenied(f"{name} needs {p}")
        self.calls.append(name)

    # ---- catalogue
    def rank(self, intent, *, limit: int = 12):
        # Ranking reads the catalogue plus the student's own Food DNA and Pocket.
        for p in (Permission.READ_CATALOGUE, Permission.READ_OWN_PROFILE, Permission.READ_OWN_BUDGET):
            self._need(p, "rank")
        self.calls[-3:] = ["rank"]
        from app.services.recommendation import rank

        return rank(self._ctx.db, self._ctx.user, intent, self._ctx.now, limit=limit)

    def item(self, item_id: uuid.UUID):
        self._need(Permission.READ_CATALOGUE, "item")
        from app.models import FoodItem

        return self._ctx.db.get(FoodItem, item_id)

    def availability(self, item):
        self._need(Permission.READ_CATALOGUE, "availability")
        from app.services.catalogue import item_availability

        return item_availability(item, self._ctx.now)

    def active_deals(self) -> dict:
        self._need(Permission.READ_CATALOGUE, "active_deals")
        from app.services.catalogue import active_deals

        return active_deals(self._ctx.db, self._ctx.now)

    def experiences(self) -> list:
        self._need(Permission.READ_CATALOGUE, "experiences")
        from sqlalchemy import select

        from app.models import Experience

        return list(self._ctx.db.scalars(select(Experience).order_by(Experience.price_per_person)))

    # ---- the requesting student's own data
    def food_dna(self):
        self._need(Permission.READ_OWN_PROFILE, "food_dna")
        from sqlalchemy import select

        from app.models import FoodPreference
        from app.services.preference_engine import DnaView

        pref = self._ctx.db.scalar(select(FoodPreference).where(FoodPreference.user_id == self._ctx.user.id))
        return pref is not None, DnaView.from_model(pref)

    def learned_profile(self, cuisines: list[str]):
        self._need(Permission.READ_OWN_HISTORY, "learned_profile")
        from app.ml.recommendation.service import scores_for

        return scores_for(self._ctx.db, self._ctx.user.id, cuisines, [])

    def pocket(self):
        self._need(Permission.READ_OWN_BUDGET, "pocket")
        from app.services.budget_engine import snapshot

        return snapshot(self._ctx.db, self._ctx.user.id, self._ctx.now)

    def budget_forecast(self) -> dict:
        self._need(Permission.READ_OWN_BUDGET, "budget_forecast")
        from app.ml.budget_prediction.forecast import forecast_for_user

        return forecast_for_user(self._ctx.db, self._ctx.user.id, self._ctx.now.date())

    # ---- live Swiggy (read-only MCP search; no carts, orders or bookings)
    def live_dishes(self, intent, **rules):
        self._need(Permission.READ_LIVE_SWIGGY, "swiggy_search_menu")
        from app.services.live_swiggy import live_dishes

        return live_dishes(intent, **rules)

    # ---- knowledge
    def knowledge(self, query: str, **filters) -> list:
        self._need(Permission.SEARCH_KNOWLEDGE, "knowledge")
        from app.rag.retrieval import search

        hits, _ = search(self._ctx.db, query, self._ctx.user.id, k=3, **filters)
        return hits

    # ---- proposals (never executed here)
    def propose(self, kind: str, summary: str, payload: dict, ttl_minutes: int = 30) -> dict:
        self._need(Permission.PROPOSE_ACTION, "propose")
        from app.models.agents import AgentAction

        a = AgentAction(task_id=self._ctx.task_id, user_id=self._ctx.user.id, kind=kind, summary=summary[:200], payload=payload,
                        expires_at=datetime.now(UTC) + timedelta(minutes=ttl_minutes))
        self._ctx.db.add(a)
        self._ctx.db.flush()
        return {"action_id": str(a.id), "kind": kind, "summary": a.summary, "requires_confirmation": True,
                "expires_at": a.expires_at.isoformat()}


class Agent:
    name: str = ""
    title: str = ""
    purpose: str = ""
    permissions: frozenset[Permission] = frozenset()
    timeout_ms: int = 3000
    max_retries: int = 1
    required: bool = False  # the task fails if a required agent fails

    def run(self, ctx: AgentContext, tools: Tools) -> dict:  # pragma: no cover - interface
        raise NotImplementedError

    def describe(self) -> dict:
        return {"name": self.name, "title": self.title, "purpose": self.purpose, "permissions": sorted(self.permissions),
                "timeout_ms": self.timeout_ms, "max_retries": self.max_retries, "required": self.required}


def execute(agent: Agent, ctx: AgentContext) -> dict:
    """Run one agent with retries and a cooperative timeout. Each attempt runs in a savepoint so a
    failed attempt leaves no partial writes behind."""
    attempts, started, error, tools = 0, time.perf_counter(), "", None
    while attempts <= agent.max_retries:
        attempts += 1
        tools = Tools(ctx, agent.permissions)
        sp = ctx.db.begin_nested()
        t0 = time.perf_counter()
        try:
            out = agent.run(ctx, tools)
            elapsed = int((time.perf_counter() - t0) * 1000)
            if elapsed > agent.timeout_ms:
                sp.rollback()
                return _step(agent, "timed_out", attempts, started, tools, {}, f"took {elapsed} ms (limit {agent.timeout_ms} ms)")
            sp.commit()
            return _step(agent, "succeeded", attempts, started, tools, out, "")
        except PermissionDenied as exc:  # a boundary violation is never retried
            sp.rollback()
            return _step(agent, "failed", attempts, started, tools, {}, f"permission denied: {exc}")
        except Exception as exc:
            sp.rollback()
            error = f"{type(exc).__name__}: {str(exc)[:160]}"
    return _step(agent, "failed", attempts, started, tools, {}, error)


def _step(agent: Agent, status: str, attempts: int, started: float, tools: Tools | None, output: dict, error: str) -> dict:
    return {"agent": agent.name, "status": status, "attempts": attempts, "duration_ms": int((time.perf_counter() - started) * 1000),
            "tools": tools.calls if tools else [], "output": output, "error": error}
