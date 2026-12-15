"""Sign in to Swiggy MCP for local development.

    python -m app.mcp_login            # sign in (opens Swiggy's page in your browser), then verify
    python -m app.mcp_login --check    # verify the stored token: lists the read-only tools offered
    python -m app.mcp_login --logout   # revoke the session and delete the stored token

You type your phone number and OTP on Swiggy's own page; this script only receives the
authorization code on http://localhost:<port>/callback. Tokens are saved outside the repository
(see app.integrations.swiggy_oauth) and are never printed.
"""

from __future__ import annotations

import argparse
import secrets
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from app.integrations import swiggy_oauth as auth

DEFAULT_PORT = 8765
WAIT_SECONDS = 300

_PAGE = """<!doctype html><meta charset="utf-8"><title>FoodVerse</title>
<body style="font-family:system-ui;max-width:32rem;margin:4rem auto;line-height:1.5">
<h1>{title}</h1><p>{body}</p><p>You can close this tab.</p></body>"""


class _Callback(BaseHTTPRequestHandler):
    result: dict = {}
    expected_state = ""
    done = threading.Event()

    def do_GET(self):  # noqa: N802 (http.server API)
        url = urlparse(self.path)
        if url.path != "/callback":
            self.send_response(404)
            self.end_headers()
            return
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if q.get("state") != self.expected_state:
            type(self).result = {"error": "state_mismatch"}
            title, body = "Sign-in rejected", "The response didn't match this sign-in attempt."
        elif "error" in q:
            type(self).result = {"error": q["error"], "description": q.get("error_description", "")}
            title, body = "Sign-in cancelled", "Swiggy returned an error. Check the terminal."
        elif "code" in q:
            type(self).result = {"code": q["code"]}
            title, body = "Signed in", "FoodVerse received the authorization. Return to the terminal."
        else:
            type(self).result = {"error": "no_code"}
            title, body = "Sign-in incomplete", "No authorization code was returned."
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(_PAGE.format(title=title, body=body).encode())
        type(self).done.set()

    def log_message(self, *args):  # keep codes out of the console
        pass


def verify() -> int:
    from app.integrations.swiggy_mcp import McpUnavailable, SwiggyMcpClient

    token = auth.current_access_token()
    if not token:
        print("No Swiggy token. Run: python -m app.mcp_login")
        return 1
    c = SwiggyMcpClient(force=True)
    ok = True
    for server in ("food", "dineout"):
        try:
            c._ensure_session(server)
            offered = sorted(c._tools[server])
            allowed = c.available_tools(server)
            print(f"{server}: {len(offered)} tools offered; read-only tools FoodVerse may use: {', '.join(allowed) or 'none'}")
        except McpUnavailable as exc:
            ok = False
            print(f"{server}: unavailable ({exc})")
    return 0 if ok else 1


def login(port: int, open_browser: bool) -> int:
    redirect_uri = f"http://localhost:{port}/callback"
    try:
        meta = auth.metadata()
        client_id = auth.register_client(meta, redirect_uri)
    except auth.SwiggyAuthError as exc:
        print(f"Couldn't start sign-in: {exc}")
        return 1
    verifier, challenge = auth.pkce_pair()
    state = secrets.token_urlsafe(24)
    _Callback.expected_state = state
    _Callback.result = {}
    _Callback.done.clear()
    try:
        server = HTTPServer(("127.0.0.1", port), _Callback)
    except OSError:
        print(f"Port {port} is busy. Re-run with --port <free port>.")
        return 1
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = auth.authorize_url(meta, client_id, redirect_uri, challenge, state)
    print("Client registered with Swiggy. Open this page and sign in with your Swiggy phone number:")
    print(url, flush=True)
    if open_browser:
        webbrowser.open(url)
    got = _Callback.done.wait(WAIT_SECONDS)
    server.shutdown()
    if not got:
        print(f"No sign-in within {WAIT_SECONDS // 60} minutes. Run the command again when ready.")
        return 1
    res = _Callback.result
    if "code" not in res:
        print(f"Sign-in failed: {res.get('error')} {res.get('description', '')}".strip())
        return 1
    try:
        tokens = auth.exchange_code(meta, res["code"], verifier, client_id, redirect_uri)
    except auth.SwiggyAuthError as exc:
        print(f"Couldn't complete sign-in: {exc}")
        return 1
    auth.save_tokens(tokens)
    print(f"Signed in. Token saved to {auth.token_path()} (outside the repository).")
    return verify()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Swiggy MCP sign-in for local development")
    p.add_argument("--check", action="store_true", help="verify the stored token")
    p.add_argument("--logout", action="store_true", help="revoke and delete the stored token")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--no-browser", action="store_true", help="print the sign-in URL without opening a browser")
    a = p.parse_args(argv)
    if a.logout:
        auth.logout()
        print("Signed out; local token deleted.")
        return 0
    if a.check:
        return verify()
    return login(a.port, not a.no_browser)


if __name__ == "__main__":
    sys.exit(main())
