from __future__ import annotations

import json

from app.config import Settings
from app.db import Database
from app.pipeline.service import run_pipeline


def main() -> int:
    settings = Settings()
    database = Database(settings.database_url)
    if settings.auto_create_tables:
        database.create_all()

    result = run_pipeline(settings, database)
    print(json.dumps(result.__dict__, indent=2, default=str))
    return 0 if result.status in {"success", "partial"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
