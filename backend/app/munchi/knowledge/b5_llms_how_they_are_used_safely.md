# LLMs: how they are used safely

In simple words: LLMs are good at understanding messy language but unreliable with facts. So FoodVerse uses them only to understand the request and to phrase answers. Choosing and checking dishes is always done by code.

The provider chain

The LLM_PROVIDER setting lists providers to try in order, e.g. gemini,groq (the production setting). Claude

( anthropic ) is also supported. Each call asks for JSON matching a Pydantic schema. If a provider hits a rate limit, times out or returns invalid JSON, the next one is tried; after the last, the rules answer. A provider with no key is simply skipped.

Gemini

→

Groq

→

Claude (optional)

→

Rules always work

Guardrails

Schema validation of every reply; nothing unvalidated reaches the ranking.

Only the request text is sent , never names, emails or budgets.

Daily AI quota: a site-wide limit (default 200 a day) and a per-visitor limit (default 15), counted in Postgres. Visitor IP addresses are stored only as a keyed hash (HMAC). Past the limit, rules answer and the student is told.

Privacy notice: when a provider is on, Crave AI says so, including that Google's free tier may use prompts to improve its products.

Call records without content: llm_calls stores provider, model, token counts and timing, never the prompt.

Are API keys set? Yes. Production (the foodverse-api Vercel project) has GEMINI_API_KEY and GROQ_API_KEY , stored as sensitive variables. The "works without keys" design is the safety net for when a key expires or runs out of free quota.

Where: backend/app/integrations/llm_provider.py (chain, validation, usage) · services/ai_quota.py (quotas) · settings in core/config.py
