from __future__ import annotations

import json
from backend.app.audit.service import verify_audit_chain
from backend.app.db.database import SessionLocal, init_db


def main() -> None:
    init_db()
    db = SessionLocal()
    try:
        res = verify_audit_chain(db)
        print(json.dumps(res, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
