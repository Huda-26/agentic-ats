from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select

from backend.app.agents.state_machine import execute_ranking_run
from backend.app.audit.service import record_audit_event
from backend.app.core.config import get_settings, load_scoring_config
from backend.app.core.security import hash_password
from backend.app.db.database import SessionLocal, init_db
from backend.app.db.models import Job, RankingRun, Resume, User
from backend.app.ingest.service import ingest_resume_to_db
from backend.app.retrieval.bm25_index import BM25Index
from backend.app.retrieval.dense_index import DenseEmbedder, DenseIndex


DEMO_USERS = [
    ("u_admin", "admin", "admin@example.com", "Alex Mercer (Admin)", "admin", "Admin@123"),
    ("u_recruiter", "recruiter", "recruiter@example.com", "Sara Khan (Recruiter)", "recruiter", "Recruiter@123"),
    ("u_approver", "approver", "approver@example.com", "David Chen (Approver)", "approver", "Approver@123"),
    ("u_auditor", "auditor", "auditor@example.com", "Nadia Ali (Auditor)", "auditor", "Auditor@123"),
]


def seed_users(db) -> None:
    for uid, uname, email, fname, role, pwd in DEMO_USERS:
        existing = db.execute(select(User).where(User.username == uname)).scalar_one_or_none()
        if not existing:
            db.add(
                User(
                    id=uid,
                    username=uname,
                    email=email,
                    full_name=fname,
                    role=role,
                    hashed_password=hash_password(pwd),
                    org_id="default-org",
                )
            )
    db.commit()


def seed_jds(db, seed_dir: Path) -> int:
    jds_path = seed_dir / "jds" / "jds.jsonl"
    count = 0
    deadlines = ["Jan 15, 2027", "Feb 10, 2027", "Mar 05, 2027", "Mar 22, 2027", "Apr 14, 2027", "May 01, 2027"]
    statuses = ["ongoing", "ongoing", "ongoing", "ongoing", "review", "ongoing"]
    for idx, line in enumerate(jds_path.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        item = json.loads(line)
        jid = item["qid"]
        existing = db.execute(select(Job).where(Job.id == jid)).scalar_one_or_none()
        if not existing:
            db.add(
                Job(
                    id=jid,
                    title=item["title"],
                    company=item["company"],
                    location=item["location"],
                    min_years=float(item["min_years"]),
                    must_have_groups_json=json.dumps(item["must_have_groups"]),
                    nice_to_have_json=json.dumps(item["nice_to_have"]),
                    raw_text=item["text"],
                    status=statuses[idx % len(statuses)],
                    openings=(idx % 4) + 2,
                    closed_count=idx % 2,
                    deadline=deadlines[idx % len(deadlines)],
                    org_id="default-org",
                )
            )
            count += 1
    db.commit()
    return count


def seed_resumes_and_indexes(db, seed_dir: Path, limit: int | None = None) -> int:
    res_dir = seed_dir / "resumes"
    files = sorted(list(res_dir.glob("*.pdf")) + list(res_dir.glob("*.docx")))
    if limit:
        files = files[:limit]

    ingested = 0
    for fpath in files:
        rid = fpath.stem
        existing = db.execute(select(Resume).where(Resume.id == rid)).scalar_one_or_none()
        if existing:
            continue
        ingest_resume_to_db(db, file_path=fpath, doc_id=rid, org_id="default-org")
        ingested += 1
        if ingested % 25 == 0:
            db.commit()
            print(f"  ingested {ingested}/{len(files)} resumes...")
    db.commit()

    # Build BM25 & Dense indexes
    settings = get_settings()
    cfg = load_scoring_config()
    all_resumes = db.execute(select(Resume).order_by(Resume.id.asc())).scalars().all()
    docs = [(r.id, r.clean_text) for r in all_resumes]

    bm25 = BM25Index(version="bm25-v1.0.0")
    bm25.build(docs)
    bm25.save(settings.indexes_dir / "bm25.json")

    embedder = DenseEmbedder(
        model_id=cfg["retrieval"]["embedding_model"],
        fallback_model_id=cfg["retrieval"]["fallback_embedding_model"],
        cache_dir=settings.models_cache_dir,
        use_fallback=settings.use_fallback_models,
    )
    dense = DenseIndex(embedder=embedder, version="dense-v1.0.0")
    dense.build(docs)
    dense.save(settings.indexes_dir)
    print(f"Built BM25 ({len(docs)} docs) and Dense ({dense.model_id}, dim={embedder.dimensions}) indexes.")
    return len(all_resumes)


def seed_initial_ranking(db) -> str:
    existing = db.execute(select(RankingRun).where(RankingRun.job_id == "J01")).scalars().first()
    if existing:
        return existing.id
    run_id = "run_seed_j01"
    run = RankingRun(
        id=run_id,
        job_id="J01",
        status="PLANNED",
        current_state="PLANNED",
        created_by="recruiter",
        org_id="default-org",
    )
    db.add(run)
    record_audit_event(
        db,
        actor="system",
        actor_role="admin",
        action="seed_initialized",
        resource_type="ranking_run",
        resource_id=run_id,
        reason="Initial seeded ranking run for J01",
    )
    db.commit()
    execute_ranking_run(db, run_id)
    return run_id


def main() -> None:
    settings = get_settings()
    init_db()
    db = SessionLocal()
    try:
        seed_users(db)
        n_jds = seed_jds(db, settings.seed_data_dir)
        print(f"Seeded {n_jds} new JDs (total JDs ready).")
        total_res = seed_resumes_and_indexes(db, settings.seed_data_dir)
        print(f"Total resumes in DB: {total_res}")
        run_id = seed_initial_ranking(db)
        print(f"Seeded initial ranking run: {run_id}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
