# The recommendation engine (Crave AI)

In simple words: Crave AI is a chat box. The student types a craving in normal words, and the engine turns it into filters, throws away anything the student can't or won't eat, scores the rest on four things, and returns up to five dishes with reasons.

Where a student sees it

The Crave AI page ( /crave-ai ) and the ask box on Home. The central demo: at 11:45 PM the demo student types

"I want something spicy, under ₹150, and preferably not too unhealthy" and gets up to five dishes that are all open at 23:45,

≤ ₹150, spice level ≥ 3, allowed by their diet and allergies, with at most two from any one restaurant. Choosing one can log the amount in Pocket.

The pipeline

Understand (intent). A rule-based parser always runs. It knows cuisines (e.g. "dosa", "chettinad" → South Indian), flavours (including "teekha" and "kaaram" for spicy), categories ("thali" → meal), price limits and "now". If LLMs are configured, they also extract a structured CraveIntent , the single contract between language and ranking. Only the request text is sent, never account data.

Hard constraints first. Remove anything that breaks diet, allergens, dislikes, the price cap (from the request, otherwise the remaining Pocket budget), "open now" and a requested spice level. The number excluded for each reason is returned, so the screen can say "12 dishes over ₹150 were skipped".

Score every surviving dish (weights configurable through WEIGHT_* settings).

Diversify: at most two picks per restaurant.

Explain: each pick shows its reasons ("Properly spicy (4/5)", "One of your Food DNA cuisines") and its score breakdown. An LLM may polish the wording, but it only receives catalogue facts.

S = 0.35·P (preference) + 0.25·B (budget fit) + 0.20·A (availability) + 0.20·N (nutrition)

Component How it is calculated

P · Preference Cuisine match (what was asked, else Food DNA), flavour and spice match (for "spicy": rises with spice level; for "mild": spice ≤ 2), category match, keywords for specific dishes, and similarity to dishes the student saved or chose. When an approved ML model exists: P = 0.5·P_rules + 0.5·P_ml .

B · Budget fit Inside the cap, cheaper scores higher but never zero: 1 − 0.55 × price/cap , plus a bonus if the price is in the student's usual range. Over the cap it drops sharply.

A · Availability 1 if open now; tapers if it opens within the hour; otherwise 0. Uses the demo clock (C1).

N · Nutrition Depends on the student's priority. "High protein": share of calories from protein. "Light": fewer calories and less fat. Dishes without nutrition data get a neutral 0.5.

Every name and price comes from the catalogue. A test checks this: each recommended dish's name and price must match the database exactly.

Where: services/intent.py (parser, CraveIntent) · services/preference_engine.py (hard rules, P and N) · services/recommendation.py (S formula, ML blend, diversity) · services/availability_engine.py (A) · services/budget_engine.py (cap) · API api/crave_ai.py · tables conversations , conversation_messages , recommendations , recommendation_feedback
