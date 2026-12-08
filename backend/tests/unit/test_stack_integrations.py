from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import faiss
from sqlalchemy import inspect

from backend.app.agents.state_machine import get_ranking_graph
from backend.app.core.config import DEFAULT_SQLITE_URL, PROJECT_ROOT, normalize_database_url
from backend.app.db.database import _make_engine, get_database_backend_info
from backend.app.retrieval.dense_index import DenseEmbedder, DenseIndex


def test_postgresql_url_normalization_and_sqlite_fallback():
    assert normalize_database_url(None) == DEFAULT_SQLITE_URL
    assert normalize_database_url("") == DEFAULT_SQLITE_URL
    assert normalize_database_url("postgres://user:pw@localhost:5432/ats") == "postgresql+psycopg://user:pw@localhost:5432/ats"
    assert normalize_database_url("postgresql://user:pw@localhost:5432/ats") == "postgresql+psycopg://user:pw@localhost:5432/ats"
    assert normalize_database_url("postgresql+psycopg://user:pw@db:5432/ats") == "postgresql+psycopg://user:pw@db:5432/ats"

    pg_eng = _make_engine("postgresql://user:pw@localhost:5432/ats")
    pg_info = get_database_backend_info(pg_eng)
    assert pg_info["is_postgres"] is True
    assert pg_info["engine"] == "postgresql"
    assert pg_info["driver"] == "psycopg"

    sq_eng = _make_engine("sqlite:///:memory:")
    sq_info = get_database_backend_info(sq_eng)
    assert sq_info["is_postgres"] is False
    assert sq_info["engine"] == "sqlite_fallback"


def test_alembic_upgrade_head_creates_schema(tmp_path: Path):
    db_file = tmp_path / "alembic_check.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    env = os.environ.copy()
    env["DATABASE_URL"] = db_url
    env.pop("ATS_DATABASE_URL", None)

    res = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(PROJECT_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Running upgrade" in (res.stdout + res.stderr)

    eng = _make_engine(db_url)
    tables = set(inspect(eng).get_table_names())
    assert {
        "users",
        "jobs",
        "resumes",
        "ranking_runs",
        "ranked_candidates",
        "agent_traces",
        "approvals",
        "audit_logs",
    } <= tables


def test_faiss_index_flat_ip_persist_reload_and_search(tmp_path: Path):
    embedder = DenseEmbedder(use_fallback=True)
    idx = DenseIndex(embedder=embedder)
    docs = [
        ("R1", "Senior Python FastAPI PostgreSQL FAISS LangGraph engineer"),
        ("R2", "Frontend React.js TypeScript Tailwind Next.js developer"),
        ("R3", "Data scientist PyTorch Hugging Face transformers NLP"),
    ]
    idx.build(docs)

    assert isinstance(idx._faiss_index, faiss.IndexFlatIP)
    assert idx._faiss_index.ntotal == 3

    idx.save(tmp_path)
    assert (tmp_path / "dense.faiss").exists()

    reloaded = DenseIndex.load(tmp_path, embedder=DenseEmbedder(use_fallback=True))
    assert isinstance(reloaded._faiss_index, faiss.IndexFlatIP)
    assert reloaded._faiss_index.ntotal == 3
    hits = reloaded.search("Python FastAPI PostgreSQL LangGraph", top_k=3)
    assert hits[0][0] == "R1"


def test_langgraph_state_graph_structure():
    compiled = get_ranking_graph()
    graph_repr = compiled.get_graph()
    node_ids = set(graph_repr.nodes.keys())
    assert {
        "route_entry",
        "planner_extractor",
        "retriever",
        "ranker",
        "critic",
        "revise_step",
        "compliance",
        "persist_awaiting",
        "complete_run",
    } <= node_ids
