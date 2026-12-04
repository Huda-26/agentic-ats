from __future__ import annotations

import json
from backend.app.core.config import PROJECT_ROOT
from backend.app.main import app


def main() -> None:
    out = PROJECT_ROOT / "docs" / "openapi.json"
    schema = app.openapi()
    out.write_text(json.dumps(schema, indent=2), encoding="utf-8")
    print(f"Exported OpenAPI {schema.get('openapi')} schema -> {out}")


if __name__ == "__main__":
    main()
