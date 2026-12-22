"""Munchi's six specialist agents.

Each agent is a small function that, given the student's message and context, returns a Brief:
passages from the verified site knowledge base, facts from read-only tools, and optional actions
(such as starting the guided tour). Agents never call an LLM and never write anything: Munchi alone
writes the final answer, from the briefs. That keeps every technical claim traceable to a source.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from app.munchi import knowledge
from app.munchi.knowledge import Source


@dataclass
class Context:
    db: Session
    user_id: uuid.UUID
    message: str
    page: str | None = None  # normalised page path, e.g. "/discover"
    at: str | None = None  # simulated campus time from the demo clock
    focus: str = ""  # what the planner asked this agent to look into


@dataclass
class Brief:
    agent: str
    sources: list[Source] = field(default_factory=list)
    facts: dict = field(default_factory=dict)
    actions: list[dict] = field(default_factory=list)
    note: str = ""


@dataclass(frozen=True)
class Agent:
    name: str
    label: str  # shown to the student while it works
    expression: str  # Munchi's face while this agent works
    purpose: str  # used in the planner prompt
    run: Callable[[Context], Brief]


def _query(ctx: Context, extra: str = "") -> str:
    return " ".join(x for x in (ctx.focus, ctx.message, extra) if x)[:400]


def _dedupe(sources: list[Source]) -> list[Source]:
    seen, out = set(), []
    for s in sources:
        key = (s.title, s.content[:80])
        if key not in seen:
            seen.add(key)
            out.append(s)
    return out


# ------------------------------------------------------------------ tools (read-only)


def tool_page_info(ctx: Context) -> Source | None:
    """What the page the student is on does, from the site map."""
    if not ctx.page:
        return None
    para = knowledge.page_paragraph(ctx.page)
    if not para:
        return None
    return Source(0, "Site map and navigation", knowledge.PAGE_NAMES.get(ctx.page, ctx.page), para, "m2_site_map_and_navigation")


def tool_catalogue_stats(ctx: Context) -> dict:
    """Live counts from the FoodVerse catalogue at the current (or simulated) campus time."""
    from sqlalchemy import func, select

    from app.models import FoodItem, Restaurant
    from app.services.availability_engine import resolve_now
    from app.services.catalogue import item_availability, load_items

    now: datetime = resolve_now(ctx.at)
    items = load_items(ctx.db)
    open_items = [i for i in items if item_availability(i, now).is_open]
    open_restaurants = {i.restaurant_id for i in open_items}
    cuisines: dict[str, int] = {}
    for i in open_items:
        cuisines[i.cuisine] = cuisines.get(i.cuisine, 0) + 1
    cheapest = min(open_items, key=lambda i: i.price, default=None)
    return {
        "campus_time": now.strftime("%H:%M"),
        "dishes_in_catalogue": ctx.db.scalar(select(func.count()).select_from(FoodItem)) or 0,
        "restaurants_in_catalogue": ctx.db.scalar(select(func.count()).select_from(Restaurant)) or 0,
        "dishes_open_now": len(open_items),
        "restaurants_open_now": len(open_restaurants),
        "top_cuisines_open_now": sorted(cuisines, key=cuisines.get, reverse=True)[:3],
        "cheapest_open_dish": ({"name": cheapest.name, "price_inr": float(cheapest.price)} if cheapest else None),
        "data": "simulated demo catalogue",
    }


# ------------------------------------------------------------------ agents


def tour_guide(ctx: Context) -> Brief:
    b = Brief("tour_guide")
    page = tool_page_info(ctx)
    if page:
        b.sources.append(page)
    nav = knowledge.document(ctx.db, "m2_site_map_and_navigation", max_chars=1600)
    if nav:
        b.sources.append(nav)
    b.actions.append({"type": "offer_tour"})
    return b


def technical_architect(ctx: Context) -> Brief:
    b = Brief("technical_architect")
    b.sources = knowledge.retrieve(ctx.db, _query(ctx, "architecture stack frontend backend database"), ctx.user_id, k=4)
    return b


def food_explorer(ctx: Context) -> Brief:
    b = Brief("food_explorer")
    b.sources = knowledge.retrieve(ctx.db, _query(ctx, "food feature"), ctx.user_id, k=3)
    try:
        b.facts["catalogue"] = tool_catalogue_stats(ctx)
    except Exception as exc:  # a tool failure leaves the brief without live facts, never breaks the answer
        b.note = f"catalogue tool unavailable ({type(exc).__name__})"
    return b


def website_assistant(ctx: Context) -> Brief:
    b = Brief("website_assistant")
    page = tool_page_info(ctx)
    if page:
        b.sources.append(page)
        b.facts["current_page"] = knowledge.PAGE_NAMES.get(ctx.page or "", ctx.page)
    b.sources += knowledge.retrieve(ctx.db, _query(ctx), ctx.user_id, k=3)
    return b


def knowledge_agent(ctx: Context) -> Brief:
    b = Brief("knowledge")
    b.sources = knowledge.retrieve(ctx.db, _query(ctx), ctx.user_id, k=4)
    return b


def system_analyst(ctx: Context) -> Brief:
    b = Brief("system_analyst")
    flow = knowledge.document(ctx.db, "a4_how_one_request_travels_through_the_syst", max_chars=1800)
    if flow:
        b.sources.append(flow)
    b.sources += knowledge.retrieve(ctx.db, _query(ctx, "data flow request pipeline"), ctx.user_id, k=3)
    return b


REGISTRY: dict[str, Agent] = {a.name: a for a in (
    Agent("tour_guide", "Tour Guide", "talking",
          "website tours, what each page is for, navigation and how to use a feature", tour_guide),
    Agent("technical_architect", "Technical Architect", "working",
          "frontend, backend, database, authentication, APIs, frameworks and libraries", technical_architect),
    Agent("food_explorer", "Food Explorer", "eating",
          "food features (Discover, Crave AI, Food DNA, Last Call, Experiences, NutriLens) and live catalogue facts",
          food_explorer),
    Agent("website_assistant", "Website Assistant", "listening",
          "general help, the current page, what to do next", website_assistant),
    Agent("knowledge", "Knowledge", "thinking",
          "looking up any FoodVerse fact in the verified knowledge base, including Munchi and its AI team", knowledge_agent),
    Agent("system_analyst", "System Analyst", "working",
          "how parts talk to each other: request flow, data flow, pipelines, design decisions", system_analyst),
)}


def run(name: str, ctx: Context) -> Brief:
    agent = REGISTRY[name]
    brief = agent.run(ctx)
    brief.sources = _dedupe([s for s in brief.sources if s.content.strip()])
    return brief
