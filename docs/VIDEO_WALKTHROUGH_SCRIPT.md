# FoodVerse: full prototype walkthrough script (Food for Thought 2.0)

**Length:** about **4 min 15 s** (13 scenes). A 3 min 30 s cut list is at the end.
**Narration:** plain Indian English, roughly 470 spoken words plus what you read off the screen. Read slowly.
**Placeholders:** fill every `[CONFIRM: …]` with your team's real research before recording the voiceover. Never read a placeholder aloud or replace it with a guess.
**Internal only:** competition rules forbid sharing submitted material publicly without Swiggy's approval. Upload the video as unlisted or link-only.

---

## What Swiggy asks for, and where the video shows it

| Swiggy's brief | Shown in scene | Implemented in FoodVerse |
|---|---|---|
| **Problem–solution fit** (prototype criterion) | 1, 2, 6 | Research-led problem; each feature answers one pain point |
| **Core user journey, start to finish** (prototype criterion) | 2 → 4 → 5 → 8 | Food DNA → ask Crave AI → live pick with reasons → confirm → Pocket updates |
| **Uses Swiggy MCP capabilities** (prototype criterion) | 4, 7 | Read-only Swiggy MCP `search_menu` around campus, inside the agents and the chat |
| **Feasibility** (prototype criterion) | 5, 12, 13 | Working app, read-only, privacy-first, admin-approved models, tested |
| Food ordering, discovery and delivery | 3, 4, 7 | 24/7 Discover, Crave AI, live Swiggy dishes with delivery times |
| Dining out and restaurant experiences | 11 | Experiences: group plans near campus (simulated booking) |
| Delivery and fulfilment experience | 4, 6 | Delivery time checked against the time before class; walk-up fallback |
| Student affordability, rewards and engagement | 5, 8, 10 | Pocket budget and forecast, budget caps in every pick, Last Call discounts |
| Campus occasions, communities and group experiences | 11 | Experiences for groups of friends |
| AI-led solutions | 4, 7, 12 | Agents, ML recommender and forecasts, cited knowledge base |
| Value for restaurant partners | 10 | Last Call turns end-of-day surplus into sales |

**What the video does not show** (it isn't built or isn't live): placing Swiggy orders, real payments, live Dineout booking, real-world ML accuracy.

---

## Scene 1 — The problem (0:00–0:20)

**Screen:** title card "FoodVerse · Team [name] · [college]" (3 s), then the FoodVerse home page.

> "It's 11:45 at night in the hostel. You're hungry, you have about ₹150 left for the day, and you don't know what's open or what's worth it. When we asked students on our campus, [CONFIRM: headline finding with sample size, e.g. 'X of N said …']. FoodVerse is our answer."

**Caption:** `Campus survey: [CONFIRM: finding], n = [CONFIRM]`

## Scene 2 — Food DNA: knowing the student (0:20–0:40)

**Screen:** Food DNA page: cuisine affinity, diet, allergies and dislikes, then the "What FoodVerse has learned" card.

> "It starts with Food DNA: your tastes, diet, allergies and budget range. Allergies and diet are hard rules nothing can break. As you save and choose dishes, FoodVerse learns what you actually like."

## Scene 3 — 24/7 Discover: what's open right now (0:40–0:55)

**Screen:** Set the header clock to **11:45 PM · Late night**, then open **24/7**.

> "Discover answers the first question students ask at night: what's still open on campus, right now."

**Caption:** `Campus catalogue in this view is simulated demo data`

## Scene 4 — Crave AI agents with live Swiggy data (0:55–1:45)

**Screen:** Set the clock back to **Live time**. Open **Crave AI → Agent mode** and run **"Something spicy and South Indian under ₹150"**. Pause on the Best fit card with the **Live from Swiggy** badge, then scroll the agent trace and pause on **Swiggy live search**.

> "Now the core of FoodVerse. I just say what I want.
> A team of specialist agents splits the job. Food DNA applies my rules. Budget sets my cap from what I said and what my Pocket allows. And the Swiggy live search agent queries Swiggy's MCP server for real dishes near our campus, right now.
> The best fit is [read the dish, restaurant and price on screen], delivering in about [read the minutes]. Every reason is visible, the trace shows what each agent did, and anything Swiggy doesn't provide, like nutrition, is labelled instead of guessed."

**Caption:** `Live from Swiggy MCP (read-only), searched around SRMIST campus`

## Scene 5 — Confirm, never auto-act (1:45–1:55)

**Screen:** Click **Confirm** on "Log ₹… for … in Pocket?" and show the **Logged** badge.

> "Agents only suggest. Nothing changes in my Pocket until I confirm, and FoodVerse never orders for me. That stays in the Swiggy app."

## Scene 6 — Honest about time (1:55–2:15)

**Screen:** Run **"I have ₹150 left for today… class in 30 minutes."** Show the note about live dishes and the walk-up pick.

> "Add a real constraint: class in 30 minutes. Swiggy's delivery times plus time to eat don't fit, so FoodVerse says so, instead of pretending, and suggests a quick walk-up option on campus."

**Caption:** `Walk-up options come from simulated campus data`

## Scene 7 — Just ask: Crave AI chat (2:15–2:27)

**Screen:** Crave AI chat. Send **"spicy dosa under ₹150"** and scroll to **Live on Swiggy near campus**.

> "Prefer a conversation? Ask Crave AI in plain words, and live Swiggy options near campus appear right under the answer."

## Scene 8 — Pocket: staying within budget (2:27–2:45)

**Screen:** Pocket: budget bar, safe-to-spend figure, then **Month-end forecast** with its explanation and unusual days.

> "Pocket keeps food spending honest. It shows what's safe to spend today, forecasts where the month is heading, explains why, and flags unusual days, so students see an overspend coming."

**Caption:** `Forecast is calculated from your own records, not by an AI model`

## Scene 9 — NutriLens: know what you're eating (2:45–2:57)

**Screen:** NutriLens: compare two dishes; point to the **Verified / Estimate** labels.

> "NutriLens compares calories, protein and value side by side, and clearly marks which numbers are verified and which are estimates."

## Scene 10 — Last Call: cheaper food, less waste (2:57–3:15)

**Screen:** Last Call: a deal card with its pickup deadline, then **Reserve for pickup** and the pickup code under **My reservations**.

> "Last Call is for tight budgets. Restaurants list end-of-day surplus at a discount, students reserve it for pickup before closing, and less food goes to waste. Restaurants recover sales and students save money."

**Caption:** `Deals and reservations are simulated in this prototype`

## Scene 11 — Experiences: food with friends (3:15–3:28)

**Screen:** Experiences: group plans, per-person price, then one detail page.

> "And for campus life beyond solo meals, Experiences suggests group outings that fit everyone's per-person budget."

**Caption:** `Experiences and bookings are simulated in this prototype`

## Scene 12 — Under the hood (3:28–3:58)

**Screen:** Admin Intelligence dashboard (local admin): Pipelines, Data quality, Models with baselines, Knowledge base. 3–4 s each.

> "Under the hood: a Next.js front end and a FastAPI back end on Postgres with pgvector. An orchestrator coordinates eight permission-scoped agents. Our hybrid recommender and our forecasts are tested against baselines, and only go live when an admin approves. A knowledge base answers with citations, and data pipelines run quality checks. Prices and nutrition always come from data, never from the AI."

**Caption:** `ML evaluated on simulated students; models need admin approval`

## Scene 13 — Feasibility and pilot (3:58–4:15)

**Screen:** Back to the live Swiggy pick in Agent mode, then the end card.

> "FoodVerse is built on Swiggy's existing MCP tools: read-only, privacy-first, searching by campus location, never personal addresses. We'd pilot it at [CONFIRM: campus] with [CONFIRM: pilot size], measuring [CONFIRM: success metric from your business case]. Thank you."

**End card (3 s):** `FoodVerse · Team [name] · [college] · Food for Thought 2.0`

---

## Cutting to about 3:30

| Cut | Saves |
|---|---|
| Drop scene 7 (chat): scene 4 already shows live Swiggy | 12 s |
| Merge scenes 9 and 11 into one 10 s montage line: "NutriLens compares nutrition, and Experiences plans group outings." | 15 s |
| Shorten scene 12 to: "Next.js and FastAPI on Postgres; eight permission-scoped agents; models tested against baselines and approved by an admin." | 12 s |
| Shorten scene 2 to two sentences | 8 s |

**Never cut:** scenes 4, 5 and 6. Together they show the core journey, Swiggy MCP and feasibility, which are the prototype scoring criteria.

## Claims to keep accurate

- "Live from Swiggy" only for cards with that badge. Everything else is demo or simulated data, and the captions say so.
- FoodVerse doesn't order, pay or book. Last Call and Experiences bookings are simulated.
- ML results are from simulated students, not real-world accuracy.
- No survey numbers you don't have.

## Pre-recording checklist

1. **Ask Claude to start the app in recording mode:** Docker, database, backend with `DATA_MODE=mcp`, frontend as a production build (no dev badge). The header should read **"Live Swiggy + demo data"**.
2. **Swiggy token valid:** `python -m app.mcp_login --check` in `backend`.
3. **Clocks:** scenes 3, 9, 10 and 11 can use demo times; **scenes 4–7 must use "Live time"**, because live Swiggy results are real-time.
4. **Warm-up:** run the scene 4 and 7 queries once before recording (live results are cached for 3 minutes).
5. **Clean state:** fresh demo student sign-in, no leftover proposals or reservations. 1920×1080, full screen, zoom 110–125%, notifications off.
6. **Never on camera:** the Swiggy sign-in page, any OTP or phone number, terminals, the token file, other tabs.
