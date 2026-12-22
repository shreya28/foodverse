# How one request travels through the system

Following one request end to end is the best way to explain the architecture. Take a student typing

"spicy under ₹150" into Crave AI:

Browser Next.js page sends POST /api/crave/…

→

Next.js server rewrites /api/* to the API project

→

FastAPI checks cookie, origin, rate limit

→

Services intent → rules → ranking

→

Postgres catalogue, Food DNA, Pocket

The browser calls /api/crave/conversations/{id}/messages on the same website address. The session cookie fv_session goes along automatically.

The Next.js server rewrites the call to the API project (the BACKEND_URL setting). Because the browser only ever sees one origin, the cookie works without cross-site settings.

FastAPI verifies the JWT in the cookie, checks the request's origin (CSRF protection) and the rate limit, and validates the body with Pydantic.

The services layer does the work: the intent parser understands the message, the preference engine removes dishes that break hard rules, and the recommendation engine scores and diversifies what is left (B4).

Postgres supplies every fact. The change-data-capture hook records events (such as "recommendation shown") in the same transaction (D1).

The response returns up to five picks, each with reasons and a score breakdown, plus metadata saying which engine answered (LLM or rules).

Where: API routers backend/app/api/*.py (product) and backend/app/api/v1/*.py (intelligence) · services backend/app/services/ · app entry point backend/app/main.py · frontend proxy frontend/next.config.*

Part B

The intelligence

Agents, RAG, machine learning, the recommendation engine, LLMs and live Swiggy data.
