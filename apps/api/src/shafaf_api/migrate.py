"""Run Alembic from the installed package: ``python -m shafaf_api.migrate upgrade head``.

Used by the Argo CD PreSync Job (handbook §11.5) and by tests; no alembic.ini needed in the image.
"""

import asyncio
import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config


def config(url: str | None = None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url or os.environ["SHAFAF_DATABASE_URL"])
    return cfg


async def initialize_role_directory(url: str) -> int:
    """Install only the shipped bilingual taxonomy when no directory is present."""
    from sqlalchemy import select, text

    from shafaf_api.db import create_sessionmaker
    from shafaf_api.models.public import RoleRef
    from shafaf_api.services.reference import seed_roles

    engine, sessions = create_sessionmaker(url, os.environ.get("SHAFAF_DB_SCHEMA", "shafaf_api"))
    try:
        async with sessions.begin() as session:
            # Serialize concurrent bootstrap jobs without blocking directory readers.
            await session.execute(text("LOCK TABLE role_refs IN SHARE ROW EXCLUSIVE MODE"))
            if await session.scalar(select(RoleRef.id).limit(1)) is not None:
                return 0
            return await seed_roles(session)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> None:
    args = argv if argv is not None else sys.argv[1:]
    action, target = ([*args, "head"] if len(args) == 1 else args or ["upgrade", "head"])[:2]
    if action == "upgrade":
        command.upgrade(config(), target)
        if target == "head":
            asyncio.run(initialize_role_directory(os.environ["SHAFAF_DATABASE_URL"]))
    elif action == "downgrade":
        command.downgrade(config(), target)
    else:
        raise SystemExit(f"unknown action {action}; use upgrade|downgrade <revision>")


if __name__ == "__main__":
    main()
