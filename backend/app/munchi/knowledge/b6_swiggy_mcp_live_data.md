# Swiggy MCP: live data

In simple words: MCP (Model Context Protocol) is a standard way for AI apps to call outside tools. Swiggy offers MCP servers to approved builders. FoodVerse connects to them read-only to search real menus, prices and delivery times near campus.

Sign-in: python -m app.mcp_login registers FoodVerse as an OAuth client (Dynamic Client Registration), opens Swiggy's own phone + OTP page, and receives the code on localhost:8765/callback using OAuth 2.1 with PKCE. The token is stored outside the repo ( ~/.foodverse/swiggy_mcp_token.json ) and refreshed automatically.

Turning it on: DATA_MODE=mcp . The header then reads "Live Swiggy + demo data".

What uses it: the Swiggy Live agent (whose picks lead the result) and a "Live on Swiggy near campus" section in Crave AI chat. Searches use the campus location, never a student's saved Swiggy addresses.

Rules on live dishes: price cap, Swiggy's veg flag, in stock, delivery time (+10 minutes to eat) against the time available, and allergy/dislike words in dish names. Swiggy does not provide spice, ingredients or nutrition, so those are never claimed. Sponsored listings are labelled.

Never: carts, orders, payments, table bookings or address tools. Only allow-listed search tools can be called.

Fallback: if Swiggy is unreachable, rate-limited or returns nothing that fits, the labelled demo catalogue is used and the reason is shown.

Status: works locally with a personal sign-in. The production deployment has no Swiggy token, so the live site uses demo data.

Builders Club access was applied for in December 2026; a "Connect your Swiggy account" flow is planned once Swiggy's integration agreement arrives.

Where: integrations/swiggy_mcp.py (MCP client, streamable HTTP JSON-RPC) · integrations/swiggy_oauth.py · services/live_swiggy.py · app/mcp_login.py

Part C

Product features

What a student sees on each screen, and how each one works underneath.
