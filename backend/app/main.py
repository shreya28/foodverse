import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import auth, crave_ai, experiences, food_discovery, food_dna, last_call, nutrition, pocket, students
from app.core.config import get_settings
from app.core.database import get_engine
from app.core.errors import register_error_handlers

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

settings = get_settings()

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
    if request.method in UNSAFE and request.url.path.startswith("/api/"):
        origin = (request.headers.get("origin") or "").rstrip("/")
        if origin and origin not in settings.origins:
            return JSONResponse(status_code=403, content={"error": {"code": "bad_origin", "message": "Request origin not allowed.", "details": None}})
        if not origin and settings.environment == "production":
            return JSONResponse(status_code=403, content={"error": {"code": "bad_origin", "message": "Missing request origin.", "details": None}})
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/api/") and not request.url.path.startswith("/api/docs"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


for r in (auth, students, food_dna, food_discovery, crave_ai, pocket, nutrition, last_call, experiences):
    app.include_router(r.router)


@app.get("/api/health", tags=["meta"])
def health(request: Request):
    with get_engine().connect() as conn:
        conn.execute(text("select 1"))
    # TEMPORARY diagnostic (remove after checking proxy IPs): 8-char hashes only, never raw addresses.
    import hashlib

    def h(v):
        return hashlib.sha256(v.encode()).hexdigest()[:8] if v else None

    diag = {k: h(request.headers.get(k)) for k in ("x-forwarded-for", "x-real-ip", "x-vercel-forwarded-for")}
    diag["xff_hops"] = len((request.headers.get("x-forwarded-for") or "").split(",")) if request.headers.get("x-forwarded-for") else 0
    diag["xff_first"] = h((request.headers.get("x-forwarded-for") or "").split(",")[0].strip())
    diag["client_host"] = h(request.client.host if request.client else None)
    return {"status": "ok", "database": "ok", "data_mode": settings.data_mode, "diag": diag}
