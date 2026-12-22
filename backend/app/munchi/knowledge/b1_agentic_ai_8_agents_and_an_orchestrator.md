# Agentic AI: 8 agents and an orchestrator

In simple words: instead of one big AI guessing an answer, a manager (the orchestrator ) splits the student's request into jobs and hands each job to a specialist. Each specialist is small, testable code that reads real data. The manager then combines their answers into picks, reasons and an offer, and shows exactly which specialist did what.

Where a student sees it

The agent mode of Crave AI (page /crave-ai/agents ). The student types a request; the screen shows the picks, notes (for example "no South Indian dish fit your budget and time"), and a trace : one row per agent with its status, attempts, duration and the tools it used. At the end it may offer: "Log ₹70 in Pocket?"

How a request is handled, step by step

1. Parse budget, minutes, group size, wording

→

2. Plan rules pick agents; LLM may add optional ones

→

3. Run agents in order, each isolated

→

4. Compose picks + notes + trace

→

5. Propose action waits for OK

Parse. Rules pull out the stated budget ("₹150 left"), the minutes available ("class in 30 minutes"), the group size and words like "cheap" or "deal".

Plan. Rules always schedule Food DNA, Budget, Discovery, Availability and Nutrition. Last Call is added for savings requests or budgets of ₹150 or less; Experience Planning for groups; Swiggy Live when a Swiggy connection exists. If an LLM is configured and the student is within the AI quota, an LLM planning prompt may add optional agents or fill in missing numbers. Its plan is checked: it can add optional agents but cannot remove required ones .

Run. Agents run in a fixed dependency order (Food DNA and Budget first, because Discovery needs their rules and cap). Each runs inside its own database savepoint with retries and a timeout.

Compose. A template builds the summary from the agents' facts. If the plan came from the LLM, the LLM may reword that summary, and the screen labels which happened.

Propose. If there is a pick, the result carries a proposed action, log_expense , that expires if not confirmed. Nothing is written to Pocket until the student clicks confirm.

The 8 agents

Agent Reads Produces

Food DNA The student's own taste profile and learned profile Hard rules (diet, allergens, dislikes) and whether personalisation is available

Budget The student's own Pocket A spending cap: the lower of the amount stated in the request and Pocket's remaining-today or safe daily spend, plus warnings

Discovery The catalogue, through the ranking engine (B4) Up to 12 ranked dishes that pass every hard rule

Swiggy Live Swiggy MCP, read-only, only when connected (B6) Live dishes near campus that pass the price cap, veg flag, in-stock, delivery-time and allergy/dislike-word rules. Network-bound: 9-second timeout and no retries, so it never hammers Swiggy's rate limits; falls back to demo data

Availability Opening hours, preparation time, distance Ready-in minutes (prep time + walking at 12 minutes per km) and whether it fits the time available, leaving 10 minutes to eat

Nutrition The nutrition table Calories and macros for each pick, labelled "verified" or "estimate"

Last Call Active discounted end-of-day listings Deals that fit the cap

Experience Planning The experiences catalogue Group suggestions; booking stays a separate, explicit flow

How agents are kept safe (the part interviewers like)

Scoped tools

Agents never touch the database directly. They receive a Tools object already bound to the signed-in student. No tool method accepts a user id, so an agent cannot read another student's data even by mistake.

Declared permissions

Each agent declares what it may do: READ_CATALOGUE , READ_OWN_PROFILE , READ_OWN_BUDGET , READ_OWN_HISTORY , SEARCH_KNOWLEDGE , READ_LIVE_SWIGGY , PROPOSE_ACTION . A call outside them is denied and not retried.

Isolation and failure handling

Each agent runs in its own database savepoint, with retries and a cooperative timeout. If one fails, the task is marked partial and the others still return their results.

Only one, harmless action log_expense is the only action kind, and it needs the student's confirmation. Payments and bookings are never agent actions. There is no SQL, shell or open web tool.

Transparency without leaking internals: the trace shows each agent's status, attempts, duration, tools and a one-line summary, but never prompts or internal reasoning. Retention: agent tasks are deleted after 30 days.

Measured behaviour (demo data): for "₹150 left, spicy, South Indian, class in 30 minutes", a full run took about 200–500 ms and picked a ₹70 dish ready in about 12 minutes, with a note that no South Indian dish fit.

Where: backend/app/agents/orchestrator.py (parse, plan, run, compose) · specialists.py (the 8 agents) · base.py and the tools gateway (permissions, scoped tools) · API backend/app/api/v1/agents.py · tables agents.tasks , agents.steps , agents.actions

API: POST /api/v1/agents/orchestrate · GET /api/v1/agents (registry) · POST /api/v1/agents/actions/{id}/confirm or /decline
