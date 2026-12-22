# Glossary of terms

Agent A piece of software with a goal and tools that does one job; here, small specialists coordinated by an orchestrator.

Orchestrator The "manager" that plans which agents run, in what order, and combines their results.

RAG Retrieval-augmented generation: search a knowledge base first, then answer only from what was found.

Embedding A list of numbers representing the meaning of text; similar meanings give nearby vectors.

pgvector / HNSW A Postgres extension for storing vectors, and the index type that finds nearest vectors fast.

tsvector / GIN Postgres's full-text search representation and the index that makes keyword search fast.

RRF Reciprocal Rank Fusion: merge rankings by summing 1/(k + rank) for each list.

Precision@k / Recall@k Of the top k results, how many are right / of all right answers, how many made the top k.

MRR Mean Reciprocal Rank: how high the first right answer appears, on average (1.0 = always first).

NDCG Normalised Discounted Cumulative Gain: ranking quality that rewards right answers near the top.

MAE Mean Absolute Error: the average size of a forecast's mistakes.

TF-IDF A way to turn text into numbers that weights words common in one document but rare overall.

Collaborative filtering Recommending from what similar users liked ("people who liked this also liked that").

Cold start Recommending for a new user with no history.

Gradient boosting An ML method that builds many small decision trees, each fixing the last one's errors.

Z-score How many standard deviations a value is from typical; "robust" uses the median so outliers don't distort it.

PSI Population Stability Index: measures how much a feature's distribution has drifted.

MLOps Practices for training, versioning, releasing and monitoring ML models.

CDC Change-data capture: turning database changes into events automatically.

Quarantine Holding bad records aside with a reason instead of failing the whole load.

LLM Large language model, such as Gemini, Llama (on Groq) or Claude.

Prompt injection Text that tries to trick an LLM into ignoring its instructions.

MCP Model Context Protocol: a standard for AI apps to call external tools and data.

OAuth 2.1 + PKCE A secure sign-in flow that lets an app act for a user without seeing their password.

JWT JSON Web Token: a signed token proving who is signed in.

CSRF Cross-site request forgery: another site triggering actions using your cookie; blocked by checking the origin.

Argon2 A modern, deliberately slow password-hashing algorithm.

HMAC A keyed hash used to verify that data (e.g. a payment) wasn't tampered with.

Serverless Code that runs on demand on the host's servers (Vercel Functions) instead of an always-on server.

Migration A versioned script that changes the database structure (Alembic).

DPDP Act India's Digital Personal Data Protection Act, 2023.
