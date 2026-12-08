# ADR-003: PostgreSQL Primary Target with Zero-Config SQLite WAL Fallback

- **Status:** Accepted
- **Context:** Production and instructor deployments expect PostgreSQL + schema migrations (`psycopg`, Alembic), while local Windows/reviewer quick-starts should work immediately without Docker or installing a database daemon.
- **Decision:** Standardize ORM models on portable SQLAlchemy 2 (`Base`) managed by Alembic (`backend/migrations/`). Rewrite `postgres://` / `postgresql://` `DATABASE_URL` values to `postgresql+psycopg://` with connection pooling, and fall back to local SQLite (`WAL` + `foreign_keys=ON`) only when `DATABASE_URL` is unset.
- **Consequences:** Single migration history works cleanly across both local development and hosted PostgreSQL instances (Neon, Supabase, RDS, Render).
