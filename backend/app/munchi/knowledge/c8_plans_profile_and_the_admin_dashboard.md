# Plans, Profile and the Admin dashboard

Plans & saved ( /orders ): the student's reservations, bookings and saved dishes. Profile ( /profile ): account details, password change and the about/disclaimer text.

Admin / Intelligence dashboard ( /admin ): visible only to admin accounts (others get a 404, as if it doesn't exist). It shows:

Pipelines: health of every scheduled job, run history, Run and Retry buttons.

Data quality: the latest check results with fix hints; quarantined records; schema changes awaiting a decision.

Approvals queue: ML model promotions and other decisions that need a human.

ML: model registry, metrics against baselines, Train buttons, demand forecast.

RAG: knowledge base health, re-index, query metrics, run evaluation.

Audit log: every admin action, recorded.

Admin accounts are created only from the command line against the database ( python -m app.cli create-admin ), never through the website or API.

Where: frontend/src/app/(app)/admin/ · backend/app/api/v1/admin.py · table admin_audit_log

Part D

The platform

Data engineering, database, security, deployment, and how to run and test it all.
