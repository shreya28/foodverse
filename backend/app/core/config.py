from functools import lru_cache
from typing import Literal

import os

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. Every secret comes from the environment, never from code."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    test_database_url: str | None = None
    jwt_secret: str = Field(min_length=32)
    jwt_expiry_hours: int = 24 * 7
    cookie_name: str = "fv_session"
    cookie_secure: bool = True
    allowed_origins: str = "http://localhost:3000"
    environment: Literal["development", "test", "production"] = "development"
    timezone: str = "Asia/Kolkata"

    # Data source: seeded demo catalogue, or Swiggy MCP when authorised credentials exist.
    data_mode: Literal["demo", "mcp"] = "demo"
    swiggy_mcp_base_url: str = "https://mcp.swiggy.com"
    swiggy_mcp_access_token: str | None = None
    # Local sign-in (python -m app.mcp_login) stores tokens here, outside the repo and OneDrive.
    swiggy_mcp_token_file: str = "~/.foodverse/swiggy_mcp_token.json"
    swiggy_mcp_address_id: str | None = None
    # Live searches run around the campus (public location), not students' saved addresses.
    campus_latitude: float = 12.8231  # SRMIST Kattankulathur
    campus_longitude: float = 80.0442
    swiggy_mcp_timeout_seconds: float = 8.0

    # LLM (optional). Without a key, Crave AI uses the deterministic rule-based engine.
    # LLM_PROVIDER is one provider or a comma-separated fallback chain, tried in order, e.g.
    # "gemini,groq". After the last one fails, the rule-based engine answers.
    llm_provider: str = "none"
    llm_api_key: str | None = None  # Anthropic key (provider "anthropic")
    llm_model: str | None = None  # Anthropic model override
    llm_base_url: str | None = None
    llm_timeout_seconds: float = 20.0
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-20b"
    # Munchi, the site companion. MUNCHI_PROVIDERS is its fallback order; providers without a key
    # (or, for Ollama, without OLLAMA_BASE_URL) are skipped. An admin can override the order at runtime.
    munchi_providers: str = "gemini,xai,openrouter,groq,ollama"
    xai_api_key: str | None = None
    xai_model: str = "grok-4-fast-non-reasoning"
    openrouter_api_key: str | None = None
    openrouter_model: str = "openrouter/auto"
    ollama_base_url: str | None = None  # e.g. http://127.0.0.1:11434 on a developer's computer
    ollama_model: str = "llama3.2"
    munchi_timeout_seconds: float = 25.0
    munchi_daily_limit: int = 300  # Munchi messages answered by an LLM per day, whole site
    munchi_visitor_daily_limit: int = 30  # per visitor IP (hashed)

    # Daily AI budget, counted in Crave AI messages (each message makes at most two LLM calls) and
    # reset at midnight IST. After a limit is reached, answers come from the rule-based engine.
    ai_daily_limit: int = 200  # whole site
    ai_visitor_daily_limit: int = 15  # per visitor IP (stored only as a salted hash)

    # Razorpay, TEST MODE ONLY: live keys (rzp_live_...) are refused, because the catalogue is demo
    # data. With no keys, bookings and reservations confirm instantly as before.
    razorpay_key_id: str | None = None
    razorpay_key_secret: str | None = None
    razorpay_webhook_secret: str | None = None
    payment_hold_minutes: int = 15  # how long an unpaid Last Call reservation holds stock

    # Blend the approved ML recommender into the preference score (no effect until a model is promoted).
    ml_ranking_enabled: bool = True

    # RAG: dense embeddings need GEMINI_API_KEY; without it retrieval is full-text only.
    rag_embeddings_enabled: bool = True
    rag_embedding_model: str = "gemini-embedding-2"

    # Recommendation weights: S = wP*P + wB*B + wA*A + wN*N
    weight_preference: float = 0.35
    weight_budget: float = 0.25
    weight_availability: float = 0.20
    weight_nutrition: float = 0.20

    # Background pipelines on Vercel: Vercel Cron sends "Authorization: Bearer $CRON_SECRET".
    cron_secret: str | None = None
    # Optional price table for LLM cost estimates, JSON: {"provider": [usd_per_m_input, usd_per_m_output]}.
    # Empty means "not priced" (the free tiers in use cost nothing), and estimates are recorded as 0.
    llm_prices: str = "{}"
    log_format: Literal["text", "json"] = "text"

    demo_password: str | None = None
    # One-click demo sign-in (no password in the browser). Keep off for any public deployment
    # unless the demo account holds only sample data.
    demo_login_enabled: bool = False

    @field_validator("database_url", "test_database_url")
    @classmethod
    def _psycopg_scheme(cls, v: str | None) -> str | None:
        """Hosted Postgres (Neon, Vercel Marketplace) hands out postgres:// URLs; SQLAlchemy needs the driver."""
        if not v:
            return v
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @property
    def serverless(self) -> bool:
        """True on Vercel Functions, where instances come and go and the database sits behind a pooler."""
        return bool(os.environ.get("VERCEL"))

    @property
    def origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def payments_enabled(self) -> bool:
        key = self.razorpay_key_id or ""
        return bool(self.razorpay_key_secret) and key.startswith("rzp_test_")

    @property
    def llm_chain(self) -> list[str]:
        """Configured providers that have a key, in fallback order."""
        keys = {"anthropic": self.llm_api_key, "gemini": self.gemini_api_key, "groq": self.groq_api_key}
        chain = [p.strip().lower() for p in self.llm_provider.split(",") if p.strip()]
        return [p for p in chain if keys.get(p)]

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_chain)

    @property
    def mcp_enabled(self) -> bool:
        if self.data_mode != "mcp":
            return False
        from pathlib import Path

        return bool(self.swiggy_mcp_access_token) or Path(self.swiggy_mcp_token_file).expanduser().is_file()


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
