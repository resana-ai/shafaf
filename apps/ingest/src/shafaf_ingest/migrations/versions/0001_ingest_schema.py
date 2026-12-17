"""Ingest schema: processed events (kept 7 days) and the hashes of texts already seen (kept 60 days, for exact duplicates).

No text, no author and no amount is stored here: a text hash and the id of the content it came from.

Revision ID: 0001
Revises:
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "processed_events",
        sa.Column("id", sa.String(80), nullable=False),
        sa.Column("consumer", sa.String(40), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id", "consumer"),
    )
    op.create_table(
        "seen_texts",
        sa.Column("text_hash", sa.String(64), nullable=False),
        sa.Column("company_id", sa.String(40), nullable=False),
        sa.Column("target_id", sa.String(40), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("text_hash", "company_id"),
    )


def downgrade() -> None:
    op.drop_table("seen_texts")
    op.drop_table("processed_events")
