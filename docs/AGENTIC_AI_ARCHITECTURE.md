# Agentic AI architecture

Crave AI's agent mode (`/crave-ai/agents`, `POST /api/v1/agents/orchestrate`) splits a request across an orchestrator and seven specialist agents. Code: `backend/app/agents/`.

## What is and isn't autonomous

| Part | How it decides |
|---|---|
| Request parsing | Rules: stated budget, minutes available, group size, "cheap/deal" wording |
| Planning | Rules always run Food DNA, Budget, Discovery, Availability and Nutrition. Last Call is added for savings requests or budgets of ₹150 or less; Experience Planning for groups. If an LLM is configured and the student is within the AI quota, the `orchestrator_plan` prompt may add optional agents or fill missing numbers. It cannot remove required agents. |
| Agents | Deterministic code over the database. No agent calls an LLM for a price, a time, nutrition or a budget. |
| Summary | A template built from agent facts. When the plan came from the LLM, the LLM may reword that summary; the UI labels which happened. |
| Actions | Agents can only **propose** `log_expense`. Nothing is written to Pocket until the student confirms. Proposals expire. |

The response's `trace` shows every agent's status, attempts, duration, tools used and a one-line summary. Internal reasoning is not exposed.

```mermaid
flowchart TD
  R[Student message] --> P[parse_request]
  P --> PL{plan}
  PL --> DNA[Food DNA agent]
  PL --> BUD[Budget agent]
  DNA & BUD --> DIS[Discovery agent<br/>rank ≤ 12 dishes]
  DIS --> AV[Availability agent<br/>prep + walk + eat ≤ time]
  DIS --> NU[Nutrition agent<br/>verified vs estimate]
  PL -. savings / ≤ ₹150 .-> LC[Last Call agent]
  PL -. group .-> EX[Experience Planning agent]
  AV & NU & LC & EX --> C[compose]
  C --> OUT[picks + notes + trace]
  C --> ACT[proposed action<br/>log_expense]
  ACT -->|student confirms| EXP[(expenses)]
```

## Agents

| Agent | Reads | Produces |
|---|---|---|
| Food DNA | Own Food DNA, learned profile | Hard rules (diet, allergens, dislikes), personalisation status |
| Budget | Own Pocket | Cap = the lower of the stated amount and Pocket's remaining-today / safe daily spend, plus warnings |
| Discovery | Catalogue via the ranking engine | Up to 12 ranked dishes that pass every hard rule |
| Availability | Opening hours, prep time, distance | Ready-in minutes (prep + 12 min/km walk) and whether it fits the time, allowing 10 minutes to eat |
| Nutrition | `nutrition_information` | Calories and macros, labelled verified or estimate |
| Last Call | Active surplus listings | Deals that fit the cap |
| Experience Planning | Experiences catalogue | Group suggestions; booking stays a separate, explicit flow |

## Safety

- **Scoped tools.** Agents receive a `Tools` object bound to the signed-in student. No tool method takes a user id, so an agent cannot read another student's data.
- **Permissions.** Each agent declares permissions (`READ_CATALOGUE`, `READ_OWN_PROFILE`, `READ_OWN_BUDGET`, `READ_OWN_HISTORY`, `SEARCH_KNOWLEDGE`, `PROPOSE_ACTION`). A call outside them is denied and not retried.
- **Isolation.** Each agent runs in a database savepoint with retries and a cooperative timeout. A failed agent marks the task `partial`; the others still return.
- **Allowed actions.** `log_expense` is the only action kind. Payments and bookings are never agent actions.
- **Retention.** Agent tasks are deleted after 30 days by `maintenance.retention`.

## Measured behaviour (dev database, demo data)

For the demo student and "₹150 left, spicy, South Indian, class in 30 minutes", the task succeeded in about 200–500 ms. The cap was ₹150 (or lower when today's Pocket target is lower). The pick was a ₹70 street-food dish, ready in about 12 minutes. A note explained that no South Indian dish fit the budget and time. These are demo-catalogue results, not real restaurants.
