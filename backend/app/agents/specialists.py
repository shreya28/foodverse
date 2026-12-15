"""The seven specialist agents. Each is deterministic code over real data; none of them calls an
LLM. (The optional LLM only helps the orchestrator pick optional agents and word the summary.)"""

import uuid

from app.agents.base import Agent, AgentContext, Permission, Tools

P = Permission
WALK_MIN_PER_KM = 12
EAT_MINUTES = 10


class FoodDnaAgent(Agent):
    name, title = "food_dna", "Food DNA"
    purpose = "Reads the student's own taste profile and learned preferences; states the hard rules other agents must respect."
    permissions = frozenset({P.READ_OWN_PROFILE, P.READ_OWN_HISTORY})
    required = True

    def run(self, ctx: AgentContext, tools: Tools) -> dict:
        has_dna, dna = tools.food_dna()
        learned = tools.learned_profile(dna.cuisines)
        rules = []
        if dna.diet_type != "any":
            rules.append(f"diet: {dna.diet_type.replace('_', ' ')}")
        rules += [f"no {a}" for a in dna.allergies] + [f"avoid {d}" for d in dna.dislikes]
        return {
            "has_food_dna": has_dna, "cuisines": dna.cuisines, "diet_type": dna.diet_type, "spice_level": dna.spice_level,
            "allergies": dna.allergies, "dislikes": dna.dislikes, "hard_rules": rules,
            "personalisation": ({"model": learned.model_version, "history_items": learned.history_items, "cold_start": learned.cold_start}
                                if learned else {"model": None, "note": "No approved ML model; rules only."}),
            "summary": ("Using your Food DNA" if has_dna else "No Food DNA yet, so sensible defaults apply")
                       + (f"; hard rules: {', '.join(rules)}." if rules else "."),
        }


class BudgetAgent(Agent):
    name, title = "budget", "Budget"
    purpose = "Works out a safe spending cap for this meal from what the student said and their own Pocket figures."
    permissions = frozenset({P.READ_OWN_BUDGET})
    required = True

    def run(self, ctx: AgentContext, tools: Tools) -> dict:
        snap = tools.pocket()
        stated = ctx.request.get("stated_budget")
        options = []
        if stated:
            options.append((float(stated), "the amount you said you have left"))
        if snap.has_budget and snap.remaining_today is not None:
            options.append((max(snap.remaining_today, 0.0), "what is left of today's Pocket target"))
        elif snap.has_budget and snap.safe_daily_spend is not None:
            options.append((max(snap.safe_daily_spend - snap.spent_today, 0.0), "your safe daily spend in Pocket"))
        cap, source = min(options, key=lambda o: o[0]) if options else (None, None)
        warnings = [a["title"] for a in snap.alerts]
        if cap is not None and cap < 40:
            warnings.append("Very little left for this meal")
        return {
            "cap": round(cap, 2) if cap is not None else None, "cap_source": source, "has_pocket_budget": snap.has_budget,
            "spent_today": snap.spent_today, "remaining_month": snap.remaining_month if snap.has_budget else None,
            "safe_daily_spend": snap.safe_daily_spend, "warnings": warnings,
            "summary": (f"Keeping this meal within ₹{cap:.0f} ({source})." if cap is not None
                        else "No budget given and no Pocket budget set, so price only affects ranking."),
        }


class DiscoveryAgent(Agent):
    name, title = "discovery", "Discovery"
    purpose = "Finds and ranks dishes that pass every hard constraint (diet, allergies, dislikes, price cap)."
    permissions = frozenset({P.READ_CATALOGUE, P.READ_OWN_PROFILE, P.READ_OWN_BUDGET})
    required = True

    def run(self, ctx: AgentContext, tools: Tools) -> dict:
        intent = ctx.request["intent"].model_copy()
        cap = ctx.results.get("budget", {}).get("cap")
        if cap is not None:
            intent.max_price = int(cap) if intent.max_price is None else int(min(intent.max_price, cap))
        if ctx.request.get("minutes_available") is not None:
            intent.availability = "open_now"
        result = tools.rank(intent, limit=12)
        return {
            "intent": intent.model_dump(), "considered": result.considered, "excluded": result.excluded, "price_cap": result.price_cap,
            "candidates": [{"id": it["id"], "name": it["name"], "restaurant": it["restaurant"]["name"], "price": it["match"]["effective_price"],
                            "cuisine": it["cuisine"], "spice_level": it["spice_level"], "score": it["match"]["score"],
                            "reasons": it["match"]["reasons"], "breakdown": it["match"]["breakdown"]} for it in result.items],
            "summary": f"{len(result.items)} dishes passed every rule out of {result.considered} considered.",
        }


class SwiggyLiveAgent(Agent):
    name, title = "swiggy_live", "Swiggy live search"
    purpose = ("Searches live Swiggy dishes around campus (read-only MCP) and applies the hard rules Swiggy's data "
               "supports: price cap, veg flag, in stock, delivery time, and allergy/dislike words in dish names.")
    permissions = frozenset({P.READ_LIVE_SWIGGY})
    timeout_ms = 9000  # network-bound: two parallel Swiggy searches
    max_retries = 0  # don't repeat calls against Swiggy's rate limits; demo fallback instead

    def run(self, ctx: AgentContext, tools: Tools) -> dict:
        dna = ctx.results.get("food_dna", {})
        res = tools.live_dishes(
            ctx.request["intent"], diet_type=dna.get("diet_type", "any"), allergies=dna.get("allergies", []),
            dislikes=dna.get("dislikes", []), cap=ctx.results.get("budget", {}).get("cap"),
            minutes_available=ctx.request.get("minutes_available"), limit=5, preferred_cuisines=dna.get("cuisines", []))
        out = res.payload()
        if not res.available:
            out["summary"] = res.reason
        else:
            out["summary"] = (f"Searched Swiggy for {', '.join(repr(q) for q in res.queries)} near campus: "
                              f"{len(res.dishes)} of {res.considered} live dishes passed your rules.")
        return out


class AvailabilityAgent(Agent):
    name, title = "availability", "Availability"
    purpose = "Checks each candidate is open now and can be collected and eaten in the time the student has."
    permissions = frozenset({P.READ_CATALOGUE})

    def run(self, ctx: AgentContext, tools: Tools) -> dict:
        minutes = ctx.request.get("minutes_available")
        checked = []
        for c in ctx.results.get("discovery", {}).get("candidates", []):
            item = tools.item(uuid.UUID(c["id"]))
            av = tools.availability(item)
            walk = round(item.restaurant.distance_km * WALK_MIN_PER_KM)
            ready = item.prep_minutes + walk
            fits = av.is_open and (minutes is None or ready + EAT_MINUTES <= minutes)
            checked.append({"id": c["id"], "open": av.is_open, "label": av.label, "prep_minutes": item.prep_minutes,
                            "walk_minutes": walk, "ready_in_minutes": ready, "fits_time": fits})
        fitting = [c for c in checked if c["fits_time"]]
        return {
            "minutes_available": minutes, "checked": checked, "fitting_ids": [c["id"] for c in fitting],
            "assumptions": f"Walking at {WALK_MIN_PER_KM} min/km and {EAT_MINUTES} minutes to eat.",
            "summary": (f"{len(fitting)} of {len(checked)} can be ready and eaten within {minutes} minutes." if minutes
                        else f"{len(fitting)} of {len(checked)} are open now."),
        }


class NutritionAgent(Agent):
    name, title = "nutrition", "Nutrition"
    purpose = "Adds calories and macros for the shortlisted dishes, labelled verified or estimate, with protein per rupee."
    permissions = frozenset({P.READ_CATALOGUE})

    def run(self, ctx: AgentContext, tools: Tools) -> dict:
        rows = []
        for c in ctx.results.get("discovery", {}).get("candidates", [])[:8]:
            n = tools.item(uuid.UUID(c["id"])).nutrition
            if n is None:
                rows.append({"id": c["id"], "available": False})
                continue
            rows.append({"id": c["id"], "available": True, "label": "verified" if n.source_type == "verified" else "estimate",
                         "calories": n.calories, "protein_g": n.protein_g, "carbs_g": n.carbs_g, "fat_g": n.fat_g, "fibre_g": n.fibre_g,
                         "protein_per_100_rupees": round(n.protein_g / c["price"] * 100, 1) if c["price"] else None,
                         "allergens": list(n.allergens)})
        est = sum(1 for r in rows if r.get("label") == "estimate")
        return {"items": rows, "summary": f"Nutrition for {len(rows)} dishes" + (f" ({est} are estimates)." if est else ".")}


class LastCallAgent(Agent):
    name, title = "last_call", "Last Call"
    purpose = "Looks for discounted end-of-day listings among the safe candidates that are within the cap."
    permissions = frozenset({P.READ_CATALOGUE})

    def run(self, ctx: AgentContext, tools: Tools) -> dict:
        deals = tools.active_deals()
        cap = ctx.results.get("budget", {}).get("cap")
        found = []
        for c in ctx.results.get("discovery", {}).get("candidates", []):  # only dishes that passed the hard rules
            d = deals.get(uuid.UUID(c["id"]))
            if d and (cap is None or d["price"] <= cap):
                found.append({"id": c["id"], "name": c["name"], **d})
        return {"deals": found, "summary": f"{len(found)} Last Call deal(s) among your options." if found else "No Last Call deals fit right now."}


class ExperiencePlanningAgent(Agent):
    name, title = "experience_planning", "Experience planning"
    purpose = "Suggests group food experiences within budget. Suggests only: booking happens in Experiences, after you confirm."
    permissions = frozenset({P.READ_CATALOGUE, P.READ_OWN_PROFILE})

    def run(self, ctx: AgentContext, tools: Tools) -> dict:
        _, dna = tools.food_dna()
        cap = ctx.results.get("budget", {}).get("cap") or ctx.request.get("stated_budget")
        group = ctx.request.get("group_size") or 2
        picks = []
        for e in tools.experiences():
            if not (e.min_group <= group <= e.max_group):
                continue
            if dna.diet_type in ("vegetarian", "vegan", "jain") and e.diet != "veg":
                continue
            if cap is not None and float(e.price_per_person) > cap:
                continue
            picks.append({"id": str(e.id), "title": e.title, "price_per_person": float(e.price_per_person), "area": e.area,
                          "duration_minutes": e.duration_minutes, "link": f"/experiences/{e.slug}", "demo_data": bool(e.is_demo)})
        return {"group_size": group, "suggestions": picks[:3], "booking": "Not booked. Open the link to review and confirm a simulated booking.",
                "summary": f"{len(picks[:3])} experience(s) fit a group of {group}" + (f" within ₹{cap:.0f} each." if cap else ".")}


AGENTS: dict[str, Agent] = {a.name: a for a in (FoodDnaAgent(), BudgetAgent(), DiscoveryAgent(), SwiggyLiveAgent(), AvailabilityAgent(),
                                                 NutritionAgent(), LastCallAgent(), ExperiencePlanningAgent())}
