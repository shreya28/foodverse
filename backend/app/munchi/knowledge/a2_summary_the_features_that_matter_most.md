# Summary: the features that matter most

If you only have two minutes with a recruiter, these are the five things to talk about, in this order. Each has a full section later.

Multi-agent orchestration with guardrails (B1). One request is split across 8 specialist agents. Each agent gets a toolbox locked to the signed-in student, declared permissions, a timeout and retries, and can only propose an action that the student must confirm.

Hybrid RAG built carefully (B2). Postgres full-text search and pgvector similarity search, combined with Reciprocal Rank

Fusion, re-ranked, filtered by access rights inside the SQL itself, and checked so the answer cannot contain a number that is not in a cited source.

LLMs never own the facts (B4, B5). Prices, timings, budgets and nutrition always come from the database. LLMs only understand the request and phrase the answer, every reply is validated against a schema, and providers fall back in a chain that ends in plain rules.

Production-style ML (B3). A hybrid recommender and a demand forecaster, measured against simple baselines, retrained weekly, and released only after an admin approves the new version.

A real data platform without extra infrastructure (D1). Change-data capture, a Postgres event bus, ingestion with quarantine, data-quality checks and scheduled pipelines, all inside one Postgres database.

Tech stack at a glance

Python FastAPI Pydantic v2 SQLAlchemy 2 Alembic psycopg 3

PostgreSQL (Neon) pgvector tsvector / GIN scikit-learn NumPy

Gemini Groq Claude Gemini embeddings Swiggy MCP OAuth 2.1 + PKCE

Next.js 16 React 19 TypeScript Tailwind v4 Radix UI Framer Motion

TanStack Query React Hook Form Zod Recharts

Vercel Vercel Cron Razorpay (test) Argon2 pytest Vitest Playwright
