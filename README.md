# Swiggy FoodVerse — concept prototype

> *Your campus. Your cravings. Your budget. One smarter food experience.*

FoodVerse is a full-stack **concept prototype** of a student food platform, piloted around
**SRMIST Kattankulathur**. It is **not an official or launched Swiggy service**. All restaurants,
schedules, prices, ratings, deals, Last Call listings and experiences are **seeded demo data** and
labelled as such in the UI. Nothing can be ordered, paid for or actually reserved.

## Modules

| Route | Module | What it does |
|---|---|---|
| `/` | Home | Time-aware picks, AI ask box, budget alert, collections |
| `/discover` | 24/7 | Filterable catalogue (slot, diet, price, cuisine, open now, protein, deals), URL-driven |
| `/crave-ai` | Crave AI | Chat recommender: intent → hard constraints → weighted ranking → explained picks |
| `/food-dna` | Food DNA | 7-step taste onboarding plus an insights dashboard |
| `/pocket` | Pocket | Monthly/weekly/daily budgets, expenses, alerts, charts, "what can I afford" |
| `/nutrilens` | NutriLens | Compare 2–4 dishes (calories, macros, ₹ per gram of protein); values are **estimates** |
| `/last-call` | Last Call | Discounted end-of-day listings with simulated pickup reservations |
| `/experiences` | Experiences | Group food experiences with simulated bookings |
| `/orders` | Plans & saved | Reservations, bookings and saved dishes |
| `/profile` | Profile | Account, password change, about/disclaimer |

### The central demo

At **11:45 PM** the demo student types:

> I want something spicy, under ₹150, and preferably not too unhealthy.

Crave AI returns up to five dishes that are all open at 23:45, priced at ₹150 or less, spice ≥ 3,
allowed by the student's Food DNA (diet, allergies, dislikes), with at most two per restaurant.
Each pick shows its reasons and score breakdown. Choosing one can log the amount in Pocket.

## Architecture

```
frontend/  Next.js 16 (App Router) · TypeScript · Tailwind v4 · Radix · Framer Motion
           TanStack Query · React Hook Form + Zod · Recharts
           /api/* is rewritten to the backend, so the browser sees a single origin.
backend/   FastAPI · Pydantic v2 · SQLAlchemy 2 · Alembic · PostgreSQL (psycopg 3)
  app/api/           auth, food_discovery, crave_ai, food_dna, pocket, nutrition,
                     last_call, experiences, students
  app/services/      availability_engine (overnight windows, meal slots, demo clock)
                     intent (rule-based parser) · preference_engine (diet/allergy rules, reasons)
                     budget_engine · recommendation (constraints + ranking) · catalogue
  app/integrations/  llm_provider (optional Gemini / Groq / Claude chain, validated JSON)
                     swiggy_mcp (read-only MCP adapter)
  app/seed.py        demo catalogue + demo student
```

### Recommendation pipeline

1. **Intent**: the rule-based parser always runs. If LLM providers are configured
   (`LLM_PROVIDER=gemini,groq`, for example), each is tried in order to extract a structured
   `CraveIntent`. Every reply is validated against the schema; a failure (rate limit, timeout,
   invalid JSON) moves to the next provider, and after the last one the rules answer.
   Only the request text is sent, never account data. A daily budget (`AI_DAILY_LIMIT` for the
   site, `AI_VISITOR_DAILY_LIMIT` per visitor, counted in Postgres with visitor IPs stored only as a
   keyed hash) protects free-tier quotas; past it, answers use the rules and tell the student. When a provider is on, Crave AI shows a
   privacy notice, including that Google's free tier may use prompts to improve its products.
2. **Hard constraints first**: diet, allergens, dislikes, price cap (from the request, otherwise the
   remaining Pocket budget), open now, and requested spice. Excluded counts are returned in
   `meta.pipeline.excluded`.
3. **Score** each remaining dish:
   `S = 0.35·P + 0.25·B + 0.20·A + 0.20·N` (preference, budget fit, availability, nutrition).
   The weights are configurable through `WEIGHT_*`.
4. **Diversify** so no restaurant has more than two picks, then **explain** with template reasons.
   The LLM may phrase the explanation, but it only receives catalogue facts. Names, prices and
   nutrition always come from the database and are never generated.

### Security

- Passwords are hashed with argon2. The JWT sits in an httpOnly, SameSite cookie (`fv_session`),
  and a `token_version` revokes sessions on logout and password change.
- An origin check on unsafe methods (CSRF) returns 403 `bad_origin`. Login and chat are
  rate-limited.
- Every row is scoped to its owner; other users get 404.
- All secrets come from environment variables, and nothing is hard-coded.
- One-click demo sign-in (`POST /api/auth/demo`) is off unless `DEMO_LOGIN_ENABLED=true`, and no
  password is sent to the browser. The demo account's password cannot be changed, and logging it
  out does not revoke other demo sessions.

## Local setup

Prerequisites: Python 3.12+, Node 20+, PostgreSQL 15+.

### 1. Database

Any PostgreSQL works. Create a user and two databases: one for the app and a **separate** one for
tests, which wipe their database.

```sql
CREATE USER foodverse WITH PASSWORD '<choose-one>';
CREATE DATABASE foodverse OWNER foodverse;
CREATE DATABASE foodverse_test OWNER foodverse;
```

To keep FoodVerse isolated from other projects, you can run a private cluster on port 5433:

```bash
initdb -D .pgdata -U postgres
pg_ctl -D .pgdata -o "-p 5433" -l .pgdata/server.log start
```

### 2. Backend

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate            # Windows;  source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
cp .env.example .env              # then fill in DATABASE_URL, JWT_SECRET, DEMO_PASSWORD …
alembic upgrade head
python -m app.seed                # add --reset to wipe and reseed
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend

```bash
cd frontend
npm install
cp .env.example .env.local        # BACKEND_URL=http://127.0.0.1:8000
npm run dev                       # http://localhost:3000
```

If port 3000 is busy, run `npx next dev -p 3100` and add `http://localhost:3100` to the backend's
`ALLOWED_ORIGINS`.

### Demo account

- Email: `demo.student@example.com`
- Password: whatever you set as `DEMO_PASSWORD`.
- With `DEMO_LOGIN_ENABLED=true`, the login page shows a one-click **Try the demo** button.
- The demo student is fictional sample data: a vegetarian SRMIST student with a Food DNA, budget and
  a few expenses.

### Demo clock

The clock pill in the header simulates any time of day, such as 23:45. It is stored in the browser
(`localStorage["fv-demo-clock"]`) and sent as `at=HH:MM`. Every availability decision uses it.

## Environment variables

See [`backend/.env.example`](backend/.env.example) and [`frontend/.env.example`](frontend/.env.example).

| Variable | Purpose |
|---|---|
| `DATABASE_URL`, `TEST_DATABASE_URL` | App and test databases. Tests refuse to run if they are equal. |
| `JWT_SECRET` | 32+ random characters |
| `ALLOWED_ORIGINS` | Frontend origin(s), comma-separated |
| `COOKIE_SECURE` | `true` in any HTTPS deployment |
| `DEMO_PASSWORD`, `DEMO_LOGIN_ENABLED` | Demo account and one-click demo |
| `LLM_PROVIDER` | `none` (default, rule-based) or a fallback chain such as `gemini,groq` |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `LLM_API_KEY` | Keys for Gemini, Groq and Claude (`anthropic`); `*_MODEL` overrides the model |
| `DATA_MODE`, `SWIGGY_MCP_*` | `demo` (default) or `mcp` |
| `BACKEND_URL` (frontend) | Where Next.js proxies `/api/*` |

## Payments (Razorpay test mode)

Experience bookings and Last Call reservations can go through **Razorpay Standard Checkout in test
mode**. No real money moves: test cards and test UPI only. Live keys (`rzp_live_…`) are refused in
code, because every listing is demo data. Without keys, both flows confirm instantly as before.

1. The API creates the booking or reservation as `pending_payment` plus a Razorpay order
   (Orders API, amount in paise). An unpaid Last Call reservation holds stock for
   `PAYMENT_HOLD_MINUTES`.
2. The browser opens Checkout with that `order_id`.
3. `POST /api/payments/verify` checks `HMAC-SHA256(order_id|payment_id, key secret)` before
   confirming. Closing Checkout calls `/api/payments/{order_id}/cancel`, which releases the hold.
4. Optional: `POST /api/payments/webhook` (`payment.captured`, `order.paid`) confirms payments whose
   tab closed early. It is authenticated by `X-Razorpay-Signature`, so it is exempt from the
   browser-origin check. Fulfilment is idempotent.

Pocket logs the spend only after payment. Cancelling a paid booking notes that no refund is needed,
because test payments move no money.

| Variable | Purpose |
|---|---|
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Test keys (`rzp_test_…`). The secret never reaches the browser. |
| `RAZORPAY_WEBHOOK_SECRET` | Optional; enables the webhook |

## Swiggy MCP

`backend/app/integrations/swiggy_mcp.py` is a **read-only** MCP client for the Swiggy Builders Club servers (`/food`, `/dineout`, …), speaking streamable-HTTP JSON-RPC.

- **Sign in locally:** `python -m app.mcp_login` registers FoodVerse as an OAuth client (Dynamic Client Registration), opens Swiggy's own phone + OTP page, and receives the code on `http://localhost:8765/callback` (OAuth 2.1 with PKCE). The token is stored outside the repo at `~/.foodverse/swiggy_mcp_token.json` and refreshed automatically. `--check` verifies it; `--logout` revokes it. On a server, set `SWIGGY_MCP_ACCESS_TOKEN` instead.
- **Turn it on:** `DATA_MODE=mcp`. The header then reads "Live Swiggy + demo data".
- **What uses live data:** the Crave AI agents (a "Swiggy live search" agent whose picks lead the result) and Crave AI chat (a "Live on Swiggy near campus" section). Searches use the campus location (`CAMPUS_LATITUDE`/`CAMPUS_LONGITUDE`), never the student's saved Swiggy addresses.
- **Rules on live dishes:** price cap, Swiggy's veg flag, in stock, delivery time (plus 10 min to eat) against the time available, and allergy/dislike words in dish names. Swiggy doesn't provide spice level, ingredients or nutrition, so those are never claimed; sponsored listings are labelled.
- **Never:** carts, orders, payments, table bookings or address tools. Only allow-listed search tools can be called.
- **Fallback:** if Swiggy is unreachable, rate-limited or returns nothing that fits, the clearly labelled demo catalogue is used and the reason is shown.
- **Still demo:** Discover, Last Call, Experiences, NutriLens and the production deployment (which has no Swiggy token).

## Tests

```bash
# Backend: 125 tests (auth/security, engines, ranking, all modules, data engineering, ML, RAG, agents). Needs TEST_DATABASE_URL.
cd backend && python -m pytest -q

# Frontend unit tests (Vitest + Testing Library), types and lint
cd frontend && npm test && npm run typecheck && npm run lint

# End-to-end (Playwright, desktop + Pixel 7). Backend and frontend must be running, demo login enabled.
cd frontend && npx playwright install chromium     # or reuse an installed browser:
PW_CHANNEL=msedge E2E_BASE_URL=http://localhost:3000 npx playwright test
```

Last local run (10 December 2026; Playwright last run 8 December):

| Suite | Result |
|---|---|
| pytest | 125 passed |
| Vitest | 8 passed |
| Playwright (Edge) | 6 passed |
| tsc and ESLint | clean |

The E2E suite covers:
- the unauthenticated redirect;
- the full 11:45 PM spicy-under-₹150 flow through to "Your pick";
- that every module page renders on desktop and mobile.

## Intelligence features

Agents, ML, data engineering and RAG are documented in [`docs/`](docs):

- [Architecture](docs/ARCHITECTURE.md), [Agentic AI](docs/AGENTIC_AI_ARCHITECTURE.md), [ML](docs/ML_ARCHITECTURE.md), [Model evaluation](docs/MODEL_EVALUATION.md)
- [Data engineering](docs/DATA_ENGINEERING.md), [Database schema](docs/DATABASE_SCHEMA.md), [API (`/api/v1`)](docs/API_DOCUMENTATION.md), [Deployment](docs/DEPLOYMENT.md)
- RAG: [architecture](docs/RAG_ARCHITECTURE.md), [ingestion](docs/RAG_DATA_INGESTION.md), [retrieval](docs/RAG_RETRIEVAL_STRATEGY.md), [evaluation](docs/RAG_EVALUATION.md), [security](docs/RAG_SECURITY.md)

Model and retrieval results come from synthetic or demo data and are labelled as such.

## Deployment (Vercel + Neon)

The prototype runs as two Vercel projects built from this repository. Every push to `main`
redeploys both.

| Project | Root | What it is |
|---|---|---|
| `foodverse` | `frontend/` | Next.js site. `BACKEND_URL` points at the API, and `/api/*` is rewritten there, so cookies stay same-origin. |
| `foodverse-api` | `backend/` | FastAPI on Vercel Functions (`sin1`), detected from `app/main.py`. |

- **Database:** Neon Postgres in Singapore, connected to `foodverse-api` through the Vercel
  Marketplace. It provides `DATABASE_URL` (pooled) and `DATABASE_URL_UNPOOLED`.
- **Build step:** `backend/pyproject.toml` sets `[tool.vercel.scripts] build = "python -m app.deploy_build"`.
  - It runs only for production builds.
  - It applies Alembic migrations over the unpooled connection, then seeds the demo catalogue and
    demo student if they are missing.
  - It is idempotent and never prints connection strings.
- **Runtime on Vercel:** SQLAlchemy uses `NullPool` with server-side prepared statements off, so
  Neon's pooler manages connections.
- **API settings:**
  - `JWT_SECRET` (sensitive)
  - `ALLOWED_ORIGINS=https://<site domain>`
  - `COOKIE_SECURE=true`
  - `ENVIRONMENT=production`
  - `DEMO_LOGIN_ENABLED=true`
  - `LLM_PROVIDER=gemini,groq`, with `GEMINI_API_KEY` and `GROQ_API_KEY` stored as Secret (free tiers)
  - `DATA_MODE=demo`
- **Dependencies:** Vercel installs the API's runtime dependencies from `backend/pyproject.toml`, not
  `requirements.txt`. Keep the two lists in sync.
- **Access:** both projects have Vercel Authentication switched off, so the site is public and
  anyone can use the one-click demo account. It holds sample data only.
- **Running E2E against a deployment:** set `E2E_BASE_URL=https://<site domain>`.
  - On Windows inside OneDrive, Files On-Demand can turn `e2e/*.spec.ts` into placeholders that
    Playwright skips ("No tests found").
  - Mark the folder "Always keep on this device", or run from a copy outside OneDrive.

## Known limitations

- This is a concept prototype, not production-ready. There is no load testing, no security audit,
  no email verification and no password reset.
- The catalogue is seeded demo data. Ratings are simulated, and nutrition values are recipe
  estimates unless marked verified.
- The rate limiter keys on the visitor's real IP. On Vercel it uses `x-vercel-forwarded-for`,
  checked on the live deployment: it is the same direct and through the site's `/api` rewrite, and
  a forged `X-Forwarded-For` is ignored. Counts are kept in memory for each function instance,
  though, so with several warm instances the real limit is looser than 10 a minute. Use a shared
  store (e.g. Redis) if it has to be strict.
- The Pocket expense list uses real dates and ignores the demo clock. Seeded expenses show as
  manual entries.
- NutriLens compare silently drops unknown dish IDs.
- Experiences log only the per-person share to Pocket.
- Swiggy MCP results are not yet merged into recommendations (see above).
- Food photos are Unsplash stock images chosen to match each dish type. They are not photos of the
  actual dishes.
