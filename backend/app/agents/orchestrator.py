"""Food Intelligence Orchestrator.

    parse request -> plan -> run agents in dependency order -> compose -> propose (never act)

Planning is rule-based: Food DNA, Budget, Discovery, Availability and Nutrition always run;
Last Call runs when the request or the budget suggests saving money; Experience planning runs
for group plans. When an LLM provider is configured (and within the AI quota), it may switch the
two optional agents on or off and fill in numbers the rules missed; its plan is validated against
the agent registry and cannot add agents, remove required ones or change permissions.

The composed answer uses only agent outputs. An LLM may reword the summary from those facts
(the same validated "crave_explain" prompt Crave AI uses); without one, a template is used.
"""

import re
import time
from datetime import UTC, datetime

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

# Load what the agents use now (at app start-up), so a step's time limit measures its work rather
# than a first-time import.
import app.ml.budget_prediction.forecast  # noqa: F401
import app.ml.recommendation.service  # noqa: F401
import app.rag.retrieval  # noqa: F401
import app.services.recommendation  # noqa: F401
from app.agents.base import AgentContext, Permission, Tools, execute
from app.agents.specialists import AGENTS
from app.services.live_swiggy import inr
from app.integrations import llm_provider
from app.models.agents import AgentStep, AgentTask

ORDER = ["food_dna", "budget", "discovery", "swiggy_live", "availability", "nutrition", "last_call", "experience_planning"]
ALWAYS = {"food_dna", "budget", "discovery", "availability", "nutrition"}
OPTIONAL = {"last_call", "experience_planning"}

_PLAN_SYSTEM = (
    "You plan which optional helpers a student food app should run for a request. Optional helpers: "
    "last_call (discounted end-of-day food; useful when saving money matters) and experience_planning "
    "(group food outings; only for plans with friends or groups). Also extract, only if stated: the rupee "
    "amount the student has left, the minutes they have before they must leave, and the group size. "
    "Never invent numbers."
)
llm_provider.register_prompt("orchestrator_plan", 1, _PLAN_SYSTEM)


class _LlmPlan(BaseModel):
    last_call: bool = False
    experience_planning: bool = False
    stated_budget: int | None = Field(None, ge=10, le=20000)
    minutes_available: int | None = Field(None, ge=5, le=600)
    group_size: int | None = Field(None, ge=2, le=30)


def parse_request(message: str) -> dict:
    from app.services.intent import parse_rule_based

    text = " " + message.lower() + " "
    intent = parse_rule_based(message)
    stated = intent.max_price if intent.max_price else None
    minutes = None
    m = re.search(r"(\d{1,3})\s*(?:min|mins|minutes)\b", text)
    if m:
        minutes = int(m.group(1))
    elif "half an hour" in text:
        minutes = 30
    elif re.search(r"\b(an|one) hour\b", text):
        minutes = 60
    group = None
    g = re.search(r"(\d{1,2})\s*(?:friends|people|of us|members)", text)
    if g:
        group = int(g.group(1)) + (1 if "friends" in g.group(0) else 0)
    elif re.search(r"\b(friends|group|gang|squad|team outing)\b", text):
        group = 4
    return {"intent": intent, "stated_budget": stated, "minutes_available": minutes, "group_size": group,
            "wants_savings": bool(re.search(r"\b(cheap|cheapest|deal|deals|discount|save|saving|broke|tight)\b", text)),
            "wants_group": group is not None}


def plan(message: str, request: dict, ai_key: str | None, db: Session) -> tuple[list[str], str, dict]:
    chosen = set(ALWAYS)
    reasons = {"food_dna": "always: hard rules", "budget": "always: spending cap", "discovery": "always: find dishes",
               "availability": "always: open now and time", "nutrition": "always: nutrition labels"}
    if request["wants_savings"] or (request["stated_budget"] is not None and request["stated_budget"] <= 150):
        chosen.add("last_call")
        reasons["last_call"] = "request or budget suggests saving money"
    from app.services import live_swiggy

    if live_swiggy.enabled():
        chosen.add("swiggy_live")
        reasons["swiggy_live"] = "Swiggy MCP is connected: search live dishes near campus"
    if request["wants_group"]:
        chosen.add("experience_planning")
        reasons["experience_planning"] = "request mentions a group"
    planner = "rules"
    if ai_key is not None:
        from app.services import ai_quota

        if ai_quota.llm_enabled() and ai_quota.try_reserve(db, ai_key) is None:
            llm = llm_provider.generate("orchestrator_plan", message, _LlmPlan, max_tokens=200)
            if llm is not None:
                planner = "llm"
                for name in OPTIONAL:  # the model can only add optional agents; it never removes what the rules chose
                    if getattr(llm, name):
                        chosen.add(name)
                        reasons.setdefault(name, "suggested by the planning model")
                for k in ("stated_budget", "minutes_available", "group_size"):
                    if request[k] is None and getattr(llm, k) is not None:
                        request[k] = getattr(llm, k)
    steps = [a for a in ORDER if a in chosen]
    return steps, planner, {a: reasons.get(a, "") for a in steps}


def run_task(db: Session, user, message: str, now: datetime, ai_key: str | None = None) -> AgentTask:
    started = time.perf_counter()
    task = AgentTask(user_id=user.id, message=message[:500], status="running")
    db.add(task)
    db.flush()
    request = parse_request(message)
    steps, planner, why = plan(message, request, ai_key, db)
    task.planner = planner
    task.plan = {"steps": [{"agent": a, "reason": why[a]} for a in steps],
                 "parsed": {k: v for k, v in request.items() if k != "intent"} | {"intent": request["intent"].model_dump()}}
    ctx = AgentContext(db=db, user=user, task_id=task.id, message=message, now=now, request=request)
    trace, failed_required = [], None
    for i, name in enumerate(steps):
        agent = AGENTS[name]
        step = execute(agent, ctx)
        trace.append(step)
        db.add(AgentStep(task_id=task.id, ord=i, agent=name, status=step["status"], attempts=step["attempts"],
                         duration_ms=step["duration_ms"], tools=step["tools"], output=step["output"], error=step["error"]))
        if step["status"] == "succeeded":
            ctx.results[name] = step["output"]
        elif agent.required:
            failed_required = name
            break
    if failed_required:
        task.status, task.error = "failed", f"{AGENTS[failed_required].title} could not complete; no recommendation was made."
        task.result = {"trace": _trace(trace)}
    else:
        task.result = compose(ctx, trace, use_llm=planner == "llm")
        task.status = "succeeded" if all(s["status"] == "succeeded" for s in trace) else "partial"
    task.finished_at = datetime.now(UTC)
    task.duration_ms = int((time.perf_counter() - started) * 1000)
    db.flush()
    return task


def _trace(trace: list[dict]) -> list[dict]:
    return [{"agent": s["agent"], "title": AGENTS[s["agent"]].title, "status": s["status"], "attempts": s["attempts"],
             "duration_ms": s["duration_ms"], "tools": s["tools"], "summary": s["output"].get("summary", ""), "error": s["error"]}
            for s in trace]


def compose(ctx: AgentContext, trace: list[dict], use_llm: bool = False) -> dict:
    r = ctx.results
    candidates = r["discovery"]["candidates"]
    avail = r.get("availability")
    by_avail = {c["id"]: c for c in (avail or {}).get("checked", [])}
    notes = []
    if avail is not None:
        fitting = [c for c in candidates if c["id"] in set(avail["fitting_ids"])]
        if not fitting and candidates:
            notes.append("Nothing can be ready in the time you have; these are the closest options that are open.")
            fitting = [c for c in candidates if by_avail.get(c["id"], {}).get("open")] or candidates
    else:
        notes.append("Opening hours could not be checked, so confirm the restaurant is open.")
        fitting = candidates
    nutrition = {n["id"]: n for n in r.get("nutrition", {}).get("items", [])}
    deals = {d["id"]: d for d in r.get("last_call", {}).get("deals", [])}
    picks = []
    for c in fitting[:3]:
        why = list(c["reasons"])
        a = by_avail.get(c["id"])
        if a:
            why.append(f"Ready in about {a['ready_in_minutes']} min ({a['prep_minutes']} prep + {a['walk_minutes']} walk)")
        n = nutrition.get(c["id"])
        if n and n.get("available"):
            why.append(f"{n['calories']} kcal, {n['protein_g']:g} g protein ({n['label']})")
        d = deals.get(c["id"])
        if d:
            why.append(f"Last Call: ₹{d['price']:.0f} instead of ₹{d['original_price']:.0f}")
        picks.append({**c, "why": why, "availability": a, "nutrition": n, "deal": d})
    live = r.get("swiggy_live")
    source = "demo"
    if live is not None and live.get("available") and live.get("dishes"):
        picks, source = [_live_pick(d, ctx.request.get("minutes_available")) for d in live["dishes"][:3]], "swiggy_live"
        notes = []  # demo-catalogue notes don't apply to live picks
    elif live is not None and not live.get("available"):
        notes.append(live.get("reason") or "Swiggy live search was unavailable, so these come from the demo catalogue.")
    elif live is not None:
        notes.append("No live Swiggy dish near campus passed your rules, so these come from the demo catalogue.")
    if not picks:
        notes.append("No dish passed all your rules. Try a higher budget or fewer restrictions.")
    wanted = ctx.request["intent"].cuisines
    if source == "demo" and picks and wanted and picks[0]["cuisine"] not in wanted:
        names = " or ".join(c.replace("_", " ").title() for c in wanted)
        notes.append(f"No {names} dish fits your budget and time right now, so these are the closest matches.")

    proposals = []
    if picks:
        top = picks[0]
        price = top["deal"]["price"] if top.get("deal") else top["price"]
        tools = Tools(ctx, frozenset({Permission.PROPOSE_ACTION}))
        ref = {"swiggy_item_id": top["id"]} if source == "swiggy_live" else {"food_item_id": top["id"]}
        proposals.append(tools.propose(
            "log_expense", f"Log {inr(price)} for {top['name']} in Pocket",
            {**ref, "source": source, "amount": price, "name": top["name"], "restaurant": top["restaurant"],
             "category": "late_night" if ctx.now.hour >= 22 or ctx.now.hour < 5 else "meals"}))

    budget = r["budget"]
    summary = _template(ctx, picks, budget, avail)
    summary_source = "template"
    if picks and use_llm:  # only when this task already passed the AI quota check
        facts = [{"name": p["name"], "restaurant": p["restaurant"], "price": p["price"], "reasons": p["why"]} for p in picks]
        worded = llm_provider.explain(ctx.message, facts, {"budget_cap": budget.get("cap"), "minutes_available": ctx.request.get("minutes_available")})
        if worded:
            summary, summary_source = worded, "llm"
    return {
        "summary": summary, "summary_source": summary_source, "picks": picks, "picks_source": source, "notes": notes,
        "swiggy_live": None if live is None else {k: live.get(k) for k in ("available", "queries", "considered", "excluded", "source_note")},
        "budget": {k: budget.get(k) for k in ("cap", "cap_source", "spent_today", "remaining_month", "safe_daily_spend", "warnings")},
        "food_dna": {k: r["food_dna"].get(k) for k in ("hard_rules", "personalisation", "summary")},
        "last_call": r.get("last_call", {}).get("deals"),
        "experiences": r.get("experience_planning"),
        "proposed_actions": proposals, "trace": _trace(trace),
        "disclaimer": (live_swiggy_note() if source == "swiggy_live" else
                       "Demo catalogue: dishes, prices and timings are sample data. Nutrition values are estimates unless marked verified."),
    }


def live_swiggy_note() -> str:
    from app.services.live_swiggy import SOURCE_NOTE

    return SOURCE_NOTE + " Nothing is ordered from FoodVerse; order in the Swiggy app if you want it."


def _live_pick(d: dict, minutes: int | None) -> dict:
    """A live Swiggy dish in the same shape as a catalogue pick. Unknown fields stay None, never guessed."""
    eta = d.get("delivery_minutes")
    return {
        "id": d["id"], "source": "swiggy_live", "name": d["name"], "restaurant": d["restaurant"]["name"],
        "restaurant_area": d["restaurant"]["area"], "distance_km": d["restaurant"]["distance_km"], "price": d["price"],
        "cuisine": None, "spice_level": None, "score": d["score"], "why": d["why"], "rating": d["rating"] or d["restaurant"]["rating"],
        "sponsored": d["sponsored"], "badge": d["badge"], "image_url": d["image_url"], "veg": d["veg"],
        "availability": {"open": True, "label": "Open on Swiggy", "mode": "delivery", "ready_in_minutes": int(eta) if eta else None,
                         "delivery_range": d["delivery_range"], "prep_minutes": None, "walk_minutes": None,
                         "fits_time": True if not minutes else bool(eta and eta + 10 <= minutes)},
        "nutrition": None, "deal": None, "reasons": d["why"],
    }


def _template(ctx: AgentContext, picks: list[dict], budget: dict, avail: dict | None) -> str:
    if not picks:
        return "I couldn't find a dish that fits all your rules right now."
    top = picks[0]
    live = top.get("source") == "swiggy_live"
    parts = [f"Best fit{' on Swiggy right now' if live else ''}: {top['name']} from {top['restaurant']} at {inr(top['price'])}."]
    if budget.get("cap") is not None:
        parts.append(f"Everything shown is within ₹{budget['cap']:.0f}.")
    if live and top["availability"].get("ready_in_minutes"):
        parts.append(f"Swiggy estimates delivery in about {top['availability']['ready_in_minutes']} minutes"
                     + (", leaving time to eat before you need to go." if ctx.request.get("minutes_available") else "."))
    elif avail and avail.get("minutes_available") and top.get("availability"):
        parts.append(f"It should be ready in about {top['availability']['ready_in_minutes']} minutes, leaving time to eat before you need to go.")
    if len(picks) > 1:
        parts.append("Alternatives: " + ", ".join(f"{p['name']} ({inr(p['price'])})" for p in picks[1:]) + ".")
    return " ".join(parts)


def task_payload(task: AgentTask) -> dict:
    return {"id": str(task.id), "status": task.status, "planner": task.planner, "plan": task.plan, "result": task.result,
            "error": task.error, "created_at": task.created_at.isoformat() if task.created_at else None,
            "duration_ms": task.duration_ms}
