# Security and privacy

Accounts and sessions

Passwords hashed with Argon2 .

Session JWT in an httpOnly, SameSite cookie ( fv_session ), so page scripts can't read it.

A token_version on each user revokes all sessions on logout or password change.

Requests

CSRF: every POST/PUT/PATCH/DELETE must come from an allowed origin, otherwise 403.

Rate limits on sign-in, chat and RAG (30 queries a minute, 10 uploads an hour).

Pydantic validates every input.

Data isolation

Every row is scoped to its owner; other users get 404 , not 403, so they can't even learn it exists.

Agents' tools are bound to the signed-in student.

RAG access control is inside the SQL.

Secrets

All keys in environment variables (Vercel "sensitive" variables in production); nothing hard-coded or committed.

Admins created only from the command line.

The cron endpoint requires a secret bearer token.

Privacy (India's DPDP Act, 2023)

Personal data (profile, preferences, expenses) stays in the public schema; analytics and ML features use ids only.

Events carry ids and numbers only. RAG query logs and LLM call records never store question or prompt text.

Only the request text is sent to an LLM, never account data. Visitor IPs for quotas are stored only as a keyed hash.

Retention: agent tasks 30 days, RAG query logs 90 days, processed events and run history pruned daily.

Known gaps (it is a prototype): no load testing or external security audit, no email verification or password reset, and the rate limiter counts per serverless instance, so with several warm instances the real limit is looser. A shared store (e.g. Redis) would make it strict.
