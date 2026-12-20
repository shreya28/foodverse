# Swiggy Builders Club application: draft answers

> **Status: submitted on 19 Dec 2026** (Developer track, Small Team, Swiggy Food, redirect https://foodverse-beige-mu.vercel.app/api/v1/swiggy/callback, demo video in Drive "Project Videos", shared as anyone-with-link viewer). Next: Swiggy emails an MCP Integration Agreement for e-signature; access follows after it is signed. Keep the video link and redirect URI unchanged until approval.

**Where:** https://mcp.swiggy.com/builders/access → **Apply as Developer** (student team; the Enterprise track is for companies).
**Who submits:** you, under your own name. Replace every `[CONFIRM: …]` first. Don't submit placeholders.
**Before submitting:** the official "Powered by Swiggy" badge is now on all live results (done 19 Dec). Still decide on the app's name (see "Brand compliance" below).

---

## 1. Who you are
[CONFIRM: your name], student developer at [CONFIRM: college], building with a team of [CONFIRM: number] for Swiggy's Food for Thought 2.0 challenge.
Team: [CONFIRM: names and roles].

## 2. What you're building
FoodVerse is a campus food companion for college students. A student describes what they want (for example, "₹150 left, something spicy, class in 30 minutes"), and specialist agents check their taste profile, budget, what's available nearby and how long it will take, then suggest a few options with reasons. Swiggy MCP supplies live dishes near campus. FoodVerse only searches: students order in the Swiggy app.

## 3. How it works (architecture)
- **Front end:** Next.js. **Back end:** FastAPI (Python) with PostgreSQL (pgvector).
- **Agents:** an orchestrator runs read-only agents (Food DNA, budget, discovery, Swiggy live search, availability, nutrition, Last Call). One agent calls Swiggy MCP.
- **Swiggy MCP use:** Food server, `search_menu` only, with the campus latitude and longitude. An allow-list blocks every cart, order, payment, address and booking tool in code. Dineout read-only tools are wired but not yet used.
- **Results:** labelled as Swiggy data, ranked by rating, delivery time and price fit. Sponsored listings are labelled and get no boost.
- **Resilience:** short caching (3 minutes), parallel requests, handling of 401 (refresh once) and 429 (back off), and a clearly labelled demo fallback.

## 4. Redirect URI(s)
- `http://localhost:8765/callback` (local development; working today)
- `https://foodverse-beige-mu.vercel.app/api/v1/swiggy/callback` (live site; to be built after approval)

## 5. Static IP ranges or gateway IPs
None today. The live API runs on Vercel serverless functions (region sin1, Singapore), which have no fixed outbound IPs on our plan. If Swiggy requires allow-listed IPs, we can route MCP calls through a fixed-egress proxy. Please tell us.

## 6. Security contact
[CONFIRM: name and email of the team member responsible for security]

## 7. Data handling and privacy declaration
- Each student signs in on Swiggy's own page (phone + OTP). FoodVerse never sees phone numbers or OTPs.
- Tokens are stored server-side only, never sent to the browser, never logged, and refreshed before expiry. Students can disconnect at any time, which revokes the session and deletes the token.
- Searches use the campus location, never the student's saved Swiggy addresses. Swiggy responses are cached for 3 minutes and not stored beyond that.
- No carts, orders or payments. The platform follows India's DPDP Act, 2023: minimal data, used only for the stated purpose.

## 8. Environment and infrastructure
Vercel (Next.js site and FastAPI API, Singapore region), Neon PostgreSQL (Singapore), HTTPS only. Secrets live in Vercel's encrypted environment variables. Deploys go through GitHub, and the code has automated tests (144+ backend tests).

## 9. Acknowledgement of Swiggy MCP terms
Tick this yourself after reading the terms on the form.

## 10–12. Optional
- **Security audit / SOC 2 / ISO:** not available (student project).
- **Expected traffic:** prototype and judging only. About [CONFIRM: e.g. under 200] tool calls a day, and no orders. A campus pilot would be about [CONFIRM: pilot size] students. We will tell you 7 days before any launch.

## Demo video (strongly recommended)
Swiggy asks for a short screen capture of the flow. Use `foodverse_demo_full.webm` after the voiceover is added, or the silent version. Upload it unlisted and paste the link: [CONFIRM: link]. If the form has no video field, email builders@swiggy.in.

---

## Brand compliance (from Swiggy's brand guidelines, 9 Oct 2026)
- **Done (19 Dec):** Swiggy's official square logo plus the exact words **"Powered by Swiggy"** on every live agent pick and over the chat's live results, at the specified sizes, spacing and contrast.
- **Identity:** keep FoodVerse distinct from Swiggy and avoid anything that implies an "official app" or endorsement. "Swiggy FoodVerse" in the app header may read as a Swiggy product. Consider "FoodVerse" with "Powered by Swiggy" for the Builders Club version. The Food for Thought submission can keep its current framing.
