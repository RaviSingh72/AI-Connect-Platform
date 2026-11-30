"""Go-live preflight verification script for AI Connect."""

import asyncio
import sys
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.db.session import get_engine


async def run_preflight() -> int:
    settings = get_settings()
    print("=== AI Connect Go-Live Preflight Check ===")
    print(f"Environment : {settings.APP_ENV}")
    print(f"Public URL  : {settings.PUBLIC_BASE_URL}")
    print(f"Database URL: {settings.DATABASE_URL.split('://')[0]}://...")
    print(f"Redis URL   : {'configured' if settings.REDIS_URL else 'in_memory_fallback (not for multi-worker prod)'}")

    db_ok = False
    try:
        engine = get_engine()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_ok = True
        print("Database    : OK")
    except Exception as exc:
        print(f"Database    : FAILED ({exc})")

    readiness = settings.integration_readiness()
    print("\nExternal Integrations:")
    for name, state in readiness.items():
        print(f"  - {name:<10}: {state}")

    blockers: list[str] = []
    if not db_ok:
        blockers.append("Database connection failed")
    if settings.DATABASE_URL.startswith("sqlite"):
        blockers.append("Using SQLite fallback instead of PostgreSQL + pgvector")
    if not settings.REDIS_URL:
        blockers.append("REDIS_URL not set (required for multi-instance production)")
    if "your-domain.example.com" in settings.PUBLIC_BASE_URL:
        blockers.append("PUBLIC_BASE_URL must be set to your real HTTPS domain or tunnel URL")
    for name, state in readiness.items():
        if state != "configured":
            blockers.append(f"{name} credentials are missing in .env")

    print("\nGo-Live Blockers:")
    if not blockers:
        print("  None! Ready for production.")
        return 0
    for item in blockers:
        print(f"  [!] {item}")
    return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run_preflight()))
