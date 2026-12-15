"""Swiggy MCP adapter (Builders Club).

Source: https://mcp.swiggy.com/builders/docs/ (read 2026-12-08). What the docs state:
  * Servers speak MCP over streamable HTTP (JSON-RPC): /food, /im (Instamart), /dineout, /scenes.
  * Auth is OAuth 2.1 with PKCE (phone + OTP sign-in). There is no static API key. Locally, sign in
    with `python -m app.mcp_login` (app/integrations/swiggy_oauth.py); on a server, supply a user
    access token as SWIGGY_MCP_ACCESS_TOKEN.
  * Production access requires approval at /builders/access/; localhost development is allowed.
  * Per-tool input schemas are NOT published on the overview pages, so this adapter never guesses
    parameters: it calls `tools/list`, reads each tool's inputSchema and only sends arguments whose
    names appear there.

Only read-only discovery tools are allow-listed. Ordering, carts and payments are deliberately
not wired up: FoodVerse is a concept prototype and must not place real orders.

If the adapter is not configured, or any call fails, callers fall back to clearly labelled demo data.
"""

import itertools
import json
import logging
import threading
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import get_settings
from app.integrations import swiggy_oauth

log = logging.getLogger("foodverse.mcp")

SERVERS = {"food": "food", "instamart": "im", "dineout": "dineout", "scenes": "scenes"}

# Documented, read-only discovery tools per server (names exactly as listed in the docs).
READ_ONLY_TOOLS = {
    "food": {"search_restaurants", "search_menu", "get_restaurant_menu"},
    "instamart": {"search_products"},
    "dineout": {"search_restaurants_dineout", "get_restaurant_details", "get_available_slots"},
    "scenes": {"discover_events", "search_events", "get_event_details", "get_events_collection"},
}


class McpUnavailable(Exception):
    pass


@dataclass
class McpResult:
    server: str
    tool: str
    data: Any


class SwiggyMcpClient:
    def __init__(self, force: bool = False) -> None:
        s = get_settings()
        self.base = s.swiggy_mcp_base_url.rstrip("/")
        self.force = force  # verification from the CLI, regardless of DATA_MODE
        self.token: str | None = None
        self.timeout = s.swiggy_mcp_timeout_seconds
        self._ids = itertools.count(1)
        self._sessions: dict[str, str | None] = {}
        self._tools: dict[str, dict[str, dict]] = {}
        self._lock = threading.Lock()  # one MCP session handshake per server, even with parallel searches

    @property
    def configured(self) -> bool:
        return self.force or get_settings().mcp_enabled

    def _headers(self, server: str) -> dict[str, str]:
        h = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        sid = self._sessions.get(server)
        if sid:
            h["Mcp-Session-Id"] = sid
        return h

    @staticmethod
    def _decode(resp: httpx.Response) -> dict:
        if resp.headers.get("content-type", "").startswith("text/event-stream"):
            for line in resp.text.splitlines():
                if line.startswith("data:"):
                    payload = json.loads(line[5:].strip())
                    if "result" in payload or "error" in payload:
                        return payload
            raise McpUnavailable("empty event stream")
        return resp.json()

    def _rpc(self, server: str, method: str, params: dict | None = None, notify: bool = False) -> Any:
        if not self.configured:
            raise McpUnavailable("Swiggy MCP is not configured")
        if self.token is None:
            self.token = swiggy_oauth.current_access_token()
            if not self.token:
                raise McpUnavailable("no Swiggy access token (run python -m app.mcp_login)")
        body: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not notify:
            body["id"] = next(self._ids)
        resp = self._post(server, body)
        if resp.status_code == 401 and (fresh := swiggy_oauth.force_refresh()):
            self.token = fresh  # one refresh, then retry once
            resp = self._post(server, body)
        if resp.status_code == 401:
            raise McpUnavailable("access token rejected or expired")
        if resp.status_code == 429:
            raise McpUnavailable(f"rate limited (Retry-After {resp.headers.get('Retry-After', '?')}s)")
        if resp.status_code >= 400:
            raise McpUnavailable(f"HTTP {resp.status_code}")
        if "mcp-session-id" in resp.headers:
            self._sessions[server] = resp.headers["mcp-session-id"]
        if notify:
            return None
        payload = self._decode(resp)
        if "error" in payload:
            raise McpUnavailable(f"MCP error {payload['error'].get('code')}: {payload['error'].get('message')}")
        return payload.get("result")

    def _post(self, server: str, body: dict) -> httpx.Response:
        try:
            return httpx.post(f"{self.base}/{SERVERS[server]}", json=body, headers=self._headers(server), timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise McpUnavailable(f"network error: {type(exc).__name__}") from exc

    def _ensure_session(self, server: str) -> None:
        if server in self._tools:
            return
        with self._lock:
            if server not in self._tools:
                self._handshake(server)

    def _handshake(self, server: str) -> None:
        self._rpc(server, "initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "foodverse-concept", "version": "0.1.0"},
        })
        self._rpc(server, "notifications/initialized", notify=True)
        listed = self._rpc(server, "tools/list", {}) or {}
        self._tools[server] = {t["name"]: t for t in listed.get("tools", [])}

    def available_tools(self, server: str) -> list[str]:
        self._ensure_session(server)
        return sorted(set(self._tools[server]) & READ_ONLY_TOOLS[server])

    def call(self, server: str, tool: str, candidate_args: dict[str, Any]) -> McpResult:
        if tool not in READ_ONLY_TOOLS.get(server, set()):
            raise McpUnavailable(f"{server}.{tool} is not an allow-listed read-only tool")
        self._ensure_session(server)
        spec = self._tools[server].get(tool)
        if spec is None:
            raise McpUnavailable(f"{server}.{tool} is not offered to this account")
        props = (spec.get("inputSchema") or {}).get("properties", {})
        args = {k: v for k, v in candidate_args.items() if k in props and v is not None}
        missing = [r for r in (spec.get("inputSchema") or {}).get("required", []) if r not in args]
        if missing:
            raise McpUnavailable(f"{server}.{tool} needs {', '.join(missing)}, which FoodVerse does not have")
        result = self._rpc(server, "tools/call", {"name": tool, "arguments": args}) or {}
        if result.get("isError"):
            raise McpUnavailable(f"{server}.{tool} returned an error")
        data = result.get("structuredContent")
        if data is None:  # fall back to the human-readable text blocks
            data = [c.get("text") for c in result.get("content", []) if c.get("type") == "text"]
        return McpResult(server, tool, data)


_client: SwiggyMcpClient | None = None


def client() -> SwiggyMcpClient:
    global _client
    if _client is None:
        _client = SwiggyMcpClient()
    return _client


def status() -> dict:
    s = get_settings()
    mode = "mcp" if s.mcp_enabled else "demo"
    return {
        "mode": mode,
        "label": "Live Swiggy + demo data" if mode == "mcp" else "Demo data",
        "servers": list(SERVERS),
        "note": (
            "Seeded SRMIST demo catalogue. Restaurants, schedules, prices, deals and experiences are simulated."
            if mode == "demo"
            else "Crave AI and the agents search live Swiggy dishes near campus (read-only MCP). Discover, Last Call, "
            "Experiences and nutrition still use the seeded demo catalogue."
        ),
    }


def search_food(query: str) -> McpResult | None:
    """Live food search for MCP mode. Returns None when unavailable so callers use demo data."""
    c = client()
    if not c.configured:
        return None
    s = get_settings()
    try:
        return c.call("food", "search_restaurants", {"query": query, "latitude": s.campus_latitude, "longitude": s.campus_longitude})
    except McpUnavailable as exc:
        log.info("Swiggy MCP unavailable, using demo data: %s", exc)
        return None
