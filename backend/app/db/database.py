from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from backend.app.core.config import get_settings, normalize_database_url


class Base(DeclarativeBase):
    pass


def _make_engine(db_url: str | None = None):
    url = normalize_database_url(db_url) if db_url else get_settings().database_url
    if url.startswith("sqlite"):
        eng = create_engine(url, connect_args={"check_same_thread": False}, future=True)

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_conn, _conn_record):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.close()

        return eng

    # PostgreSQL engine (SQLAlchemy + psycopg)
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        future=True,
    )


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def get_database_backend_info(target_engine=None) -> dict[str, str | bool]:
    eng = target_engine or engine
    dialect = eng.dialect.name
    is_postgres = dialect == "postgresql"
    return {
        "engine": "postgresql" if is_postgres else "sqlite_fallback",
        "driver": "psycopg" if is_postgres else "sqlite3",
        "configured_via": "DATABASE_URL" if is_postgres else "fallback_local_sqlite",
        "is_postgres": is_postgres,
    }


def init_db(target_engine=None) -> None:
    eng = target_engine or engine
    import backend.app.db.models  # noqa: F401
    Base.metadata.create_all(bind=eng)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
