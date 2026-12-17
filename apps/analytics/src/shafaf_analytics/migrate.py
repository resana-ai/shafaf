"""``python -m shafaf_analytics migrate``: create or upgrade the ``shafaf_analytics`` schema."""

import os
from pathlib import Path

from alembic import command
from alembic.config import Config


def config(url: str | None = None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url or os.environ["SHAFAF_DATABASE_URL"])
    return cfg


def main() -> None:
    command.upgrade(config(), "head")
