# FoodVerse: resume entry

Every claim below matches the code in this repository. Nothing is an invented metric.
The GitHub repo is private, so it is not linked.

## LaTeX (paste into Overleaf, first entry under "Projects")

```latex
\noindent\textbf{FoodVerse -- Agentic AI \& RAG Food Platform} --
\href{https://foodverse-beige-mu.vercel.app}{Live demo} $|$
\href{https://drive.google.com/file/d/1OXxKPxntMSLTXQZwSzvcGtdnQZwgH1JC/view?usp=sharing}{Demo video}
\hfill {\small Python, FastAPI, Next.js, PostgreSQL, pgvector, scikit-learn, LLMs}
\begin{itemize}
  \item Built for Swiggy's Food for Thought 2.0 case competition (team of 4; my role: Agentic AI \& RAG): an AI food
        planner that picks meals by a student's budget, taste, diet, nutrition and what is open right now.
  \item \textbf{Agentic AI:} orchestrator plans and runs 8 specialist agents (Food DNA, budget, discovery, availability,
        nutrition, live Swiggy menu, surplus food, group plans) with per-agent permissions, scoped tools, timeouts and
        retries; agents only \emph{propose} actions, which run after the student confirms.
  \item \textbf{RAG:} hybrid retrieval (pgvector dense + PostgreSQL full-text) fused with Reciprocal Rank Fusion and
        re-ranked, access control enforced inside SQL; cited answers that abstain when unsupported; evaluated with
        precision@k, recall@k, MRR and NDCG, plus citation validity and number faithfulness.
  \item \textbf{ML (scikit-learn):} hybrid recommender (TF-IDF content model + item-item collaborative filtering +
        popularity, cold-start from taste profile) and a Poisson gradient-boosting demand forecaster, both scored
        against baselines (NDCG@k, MAE, RMSE) with weekly retraining and admin-approved promotion.
  \item \textbf{LLMs \& platform:} Gemini/Groq/Claude fallback chain with schema-validated JSON (prices and facts always
        from the database); Swiggy MCP integration (OAuth 2.1 + PKCE); change-data-capture event bus, data-quality
        checks and scheduled pipelines; Argon2 auth, CSRF and rate limits; 146 backend tests; deployed on Vercel + Neon.
\end{itemize}
```

## Plain text (for Word, Google Docs or forms)

**FoodVerse – Agentic AI & RAG Food Platform** – Live demo | Demo video
*Python, FastAPI, Next.js, PostgreSQL, pgvector, scikit-learn, LLMs*

- Built for Swiggy's Food for Thought 2.0 case competition (team of 4; my role: Agentic AI & RAG): an AI food planner that picks meals by a student's budget, taste, diet, nutrition and what is open right now.
- **Agentic AI:** orchestrator plans and runs 8 specialist agents (Food DNA, budget, discovery, availability, nutrition, live Swiggy menu, surplus food, group plans) with per-agent permissions, scoped tools, timeouts and retries; agents only propose actions, which run after the student confirms.
- **RAG:** hybrid retrieval (pgvector dense + PostgreSQL full-text) fused with Reciprocal Rank Fusion and re-ranked, access control enforced inside SQL; cited answers that abstain when unsupported; evaluated with precision@k, recall@k, MRR and NDCG, plus citation validity and number faithfulness.
- **ML (scikit-learn):** hybrid recommender (TF-IDF content model + item-item collaborative filtering + popularity, cold-start from taste profile) and a Poisson gradient-boosting demand forecaster, both scored against baselines (NDCG@k, MAE, RMSE) with weekly retraining and admin-approved promotion.
- **LLMs & platform:** Gemini/Groq/Claude fallback chain with schema-validated JSON (prices and facts always from the database); Swiggy MCP integration (OAuth 2.1 + PKCE); change-data-capture event bus, data-quality checks and scheduled pipelines; Argon2 auth, CSRF and rate limits; 146 backend tests; deployed on Vercel + Neon.

Links:
- Live demo: https://foodverse-beige-mu.vercel.app
- Demo video: https://drive.google.com/file/d/1OXxKPxntMSLTXQZwSzvcGtdnQZwgH1JC/view?usp=sharing

## Skills section additions

- Backend / Web: add **FastAPI, SQLAlchemy, Alembic**
- Databases: add **PostgreSQL, pgvector**
- AI / ML: add **Agentic AI (multi-agent orchestration), scikit-learn, Model Context Protocol (MCP)**; RAG is already listed
