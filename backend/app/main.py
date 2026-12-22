import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import auth, crave_ai, experiences, food_discovery, food_dna, last_call, munchi, nutrition, payments, pocket, students
from app.core.config import get_settings
from app.core.database import get_engine
from app.api.v1 import admin as v1_admin
from app.api.v1 import data_admin as v1_data_admin
from app.api.v1 import ml as v1_ml
from app.api.v1 import agents as v1_agents
from app.api.v1 import rag as v1_rag
from app.api.v1 import events as v1_events
from app.api.v1 import health as v1_health
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_format)
access_log = logging.getLogger("foodverse.access")

app = FastAPI(
    title="Swiggy FoodVerse API (concept prototype)",
    description=(
        "Backend for FoodVerse, an independent student food concept prototype. "
        "Not an official Swiggy product. Demo mode serves a seeded, simulated SRMIST catalogue."
    ),
    version="0.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
register_error_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
)

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def csrf_origin_check(request: Request, call_next):
    """Cookies are SameSite=Lax; state-changing requests must also come from an allowed origin."""
    # The Razorpay webhook is server-to-server (no Origin, no cookies) and is authenticated by its HMAC.
    if request.method in UNSAFE and request.url.path.startswith("/api/") and request.url.path != payments.WEBHOOK_PATH:
        origin = (request.headers.get("origin") or "").rstrip("/")
        if origin and origin not in settings.origins:
            return JSONResponse(status_code=403, content={"error": {"code": "bad_origin", "message": "Request origin not allowed.", "details": None}})
        if not origin and settings.environment == "production":
            return JSONResponse(status_code=403, content={"error": {"code": "bad_origin", "message": "Missing request origin.", "details": None}})
    request_id = uuid.uuid4().hex[:16]
    started = time.perf_counter()
    response = await call_next(request)
    # Structured access log: method, path template-free path, status, latency. No query strings,
    # bodies, cookies or user identifiers.
    access_log.info("request", extra={"request_id": request_id, "method": request.method, "path": request.url.path,
                                      "status": response.status_code, "ms": round((time.perf_counter() - started) * 1000, 1)})
    response.headers["X-Request-ID"] = request_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/api/") and not request.url.path.startswith("/api/docs"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


for r in (auth, students, food_dna, food_discovery, crave_ai, pocket, nutrition, last_call, experiences, payments, munchi):
    app.include_router(r.router)
for r in (v1_health, v1_events, v1_admin, v1_data_admin, v1_ml, v1_rag, v1_agents):
    app.include_router(r.router)
app.include_router(v1_admin.internal)
app.include_router(munchi.admin)
app.include_router(v1_data_admin.student)


@app.get("/api/health", tags=["meta"])
def health():
    with get_engine().connect() as conn:
        conn.execute(text("select 1"))
    return {"status": "ok", "database": "ok", "data_mode": settings.data_mode}
