# FoodVerse architecture

FoodVerse is a student concept prototype: a Next.js frontend and a FastAPI backend on one Postgres database. In demo mode every restaurant, dish, price and timing is sample data. It is not an official Swiggy product.

## System overview

```mermaid
flowchart LR
  subgraph Browser
    UI[Next.js app<br/>React Query]
  end
  subgraph Vercel
    FE[Next.js server<br/>/api/* rewrite]
    API[FastAPI<br/>/api and /api/v1]
    CRON[Vercel Cron]
  end
  subgraph Postgres["Postgres (pgvector)"]
    PUB[(public<br/>app tables)]
    ING[(ingest)]
    ANA[(analytics)]
    FEA[(features)]
    ML[(ml)]
    RAG[(rag)]
    AG[(agents)]
  end
  LLM[[Optional LLM<br/>Gemini / Groq / OpenAI-compatible]]
  EMB[[Optional Gemini embeddings]]

  UI --> FE --> API
  CRON -- "Bearer CRON_SECRET" --> API
  API --> PUB & ING & ANA & FEA & ML & RAG & AG
  API -. "wording only" .-> LLM
  API -. "vectors only" .-> EMB
```

## Layers

| Layer | Where | Responsibility |
|---|---|---|
| Product APIs | `backend/app/api/*.py` | Auth, Discover, Crave AI chat, Food DNA, Pocket, NutriLens, Last Call, Experiences, payments (Razorpay test mode) |
| Intelligence APIs | `backend/app/api/v1/*.py` | Agents, ML, RAG, events, admin |
| Deterministic engines | `backend/app/services/` | Ranking rules, budget maths, availability, nutrition comparison |
| Data engineering | `backend/app/data_engineering/` | Ingestion, validation, quarantine, quality checks, approvals |
| ML | `backend/app/ml/` | Recommender, demand forecast, budget forecast, registry, evaluation |
| RAG | `backend/app/rag/` | Loaders, chunking, embeddings, hybrid retrieval, grounded answers, evaluation |
| Agents | `backend/app/agents/` | Orchestrator, seven specialist agents, a scoped tools gateway |
| Jobs | `backend/app/tasks/` | Postgres-backed pipelines and runs, triggered by cron, by admins or by `python -m app.worker` |

## Design rules

- **Numbers come from code and the database, never from an LLM.** Prices, availability, nutrition, budgets and transactions come from the catalogue and the student's records. An LLM (when configured) may only reword facts it is given or suggest a plan, and its output is checked.
- **Everything works without AI credentials.** With no LLM key, planning and summaries are rule-based. With no embedding key, RAG uses full-text search only.
- **No unnecessary infrastructure.** No Kafka, Celery or Redis. Jobs are rows in `pipeline_runs`, events are rows in `events`.
- **Demo and MCP modes are separate.** `DATA_MODE=demo` uses the seeded catalogue; `DATA_MODE=mcp` is reserved for a real Swiggy MCP connection and is never mixed with demo data.
- **People approve consequential changes.** Model promotion, breaking schema changes and quarantine reprocessing go through `ingest.approval_requests` and run only after an admin approves.

## Request flow: Crave AI agents

```mermaid
sequenceDiagram
  participant S as Student
  participant API as /api/v1/agents/orchestrate
  participant O as Orchestrator
  participant A as Agents (via Tools gateway)
  participant DB as Postgres
  S->>API: "₹150 left, spicy, class in 30 min"
  API->>O: parse_request + plan (rules, optional LLM)
  loop each planned agent
    O->>A: execute (savepoint, retries, timeout)
    A->>DB: read own profile / budget / catalogue
  end
  O->>DB: store task, steps, proposed action
  O-->>S: picks + trace + "Log ₹70 in Pocket?"
  S->>API: confirm action
  API->>DB: insert expense (source crave_ai)
```

See also: [AGENTIC_AI_ARCHITECTURE.md](AGENTIC_AI_ARCHITECTURE.md), [ML_ARCHITECTURE.md](ML_ARCHITECTURE.md), [DATA_ENGINEERING.md](DATA_ENGINEERING.md), [RAG_ARCHITECTURE.md](RAG_ARCHITECTURE.md), [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md), [API_DOCUMENTATION.md](API_DOCUMENTATION.md), [DEPLOYMENT.md](DEPLOYMENT.md).
