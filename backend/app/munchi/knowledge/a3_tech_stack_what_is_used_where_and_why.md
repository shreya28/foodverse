# Tech stack: what is used where, and why

One repository holds two apps: the frontend (the website, in frontend/ ) and the backend (the API and all intelligence, in backend/ ). They are deployed as two Vercel projects that share one Postgres database.

Layer Technology What it does in FoodVerse Where

Website Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS v4, Radix UI, Framer Motion, lucide icons Every screen. Requests to /api/* are forwarded (rewritten) to the backend, so the browser sees one website and cookies stay simple. frontend/src/app/

Data & forms TanStack Query, React Hook Form, Zod, Recharts TanStack Query caches API calls; React Hook Form + Zod validate forms; Recharts draws budget and nutrition charts. frontend/src/

API Python, FastAPI, Pydantic v2 All REST endpoints. Pydantic validates every request body and shapes every response. backend/app/api/

Database access SQLAlchemy 2, Alembic, psycopg 3 Table models and queries; Alembic applies versioned schema migrations (0001–0010) on every production deploy. backend/app/models/, alembic/

Database PostgreSQL on Neon, pgvector (HNSW index), tsvector (GIN index) App data, vectors for RAG, keyword search, events, job runs, ML models, agent traces. 7 schemas. D2

Agentic AI Own small framework in Python Orchestrator, 8 agents, permission-checked tools gateway. backend/app/agents/

RAG pgvector, Postgres full-text, Gemini embeddings (768-d), pypdf Ingest, chunk, embed, hybrid search, grounded answers with citations, evaluation. backend/app/rag/

Machine learning scikit-learn (training only), NumPy (serving) Recommender, demand forecast, budget forecast, model registry, evaluation. backend/app/ml/

LLMs Gemini, Groq, Claude (configurable chain) Understand requests and phrase answers; every reply validated. integrations/llm_provider.py

Live data Swiggy MCP (Model Context Protocol), OAuth 2.1 + PKCE Read-only search of real menus near campus. integrations/swiggy_mcp.py

Payments Razorpay Standard Checkout (test mode only) Optional test payments for bookings and Last Call reservations. integrations/razorpay.py

Data platform Postgres event bus, job runner, Vercel Cron Change-data capture, ingestion, quality checks, scheduled pipelines. events/, data_engineering/, tasks/

Security Argon2, JWT in httpOnly cookie, CSRF origin check, rate limits Sign-in, sessions, per-user data isolation, abuse limits. backend/app/core/

Hosting Vercel (2 projects, Singapore region), Neon (Singapore) A push to main on GitHub deploys both automatically. vercel.json

Testing pytest, Vitest + Testing Library, Playwright, ESLint, TypeScript 146 backend tests, frontend unit tests, end-to-end browser tests on desktop and mobile. backend/tests/, frontend/e2e/

Three design rules that shaped everything

1 · Facts come from the database

Prices, availability, nutrition, budgets and transactions are read from the database. An LLM may only reword facts it is handed, and its output is checked.

2 · Works with no AI keys

A safety net, already built: if an AI key expires, runs out of free quota or the provider is down, rules answer instead of an error, and RAG falls back to keyword search. Production does have Gemini and Groq keys.

3 · No unnecessary infrastructure

No Kafka, Celery or Redis. Jobs and events are rows in Postgres, which suits serverless hosting and the current scale. A real queue is the upgrade path if load grows.
