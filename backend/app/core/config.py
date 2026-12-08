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
    swiggy_mcp_address_id: str | None = None
    swiggy_mcp_timeout_seconds: float = 8.0

    # LLM (optional). Without a key, Crave AI uses the deterministic rule-based engine.
    llm_provider: Literal["none", "anthropic"] = "none"
    llm_api_key: str | None = None
    llm_model: str | None = None
    llm_base_url: str | None = None
    llm_timeout_seconds: float = 20.0

    # Recommendation weights: S = wP*P + wB*B + wA*A + wN*N
    weight_preference: float = 0.35
    weight_budget: float = 0.25
    weight_availability: float = 0.20
    weight_nutrition: float = 0.20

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
    def llm_enabled(self) -> bool:
        return self.llm_provider != "none" and bool(self.llm_api_key)

    @property
    def mcp_enabled(self) -> bool:
        return self.data_mode == "mcp" and bool(self.swiggy_mcp_access_token)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
