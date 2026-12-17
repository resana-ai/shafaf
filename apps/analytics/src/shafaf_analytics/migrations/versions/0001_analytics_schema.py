"""Analytics schema: the pseudonymous facts, the batching state of every published cell and the run log.

The ``facts`` table is a rebuildable copy: the nightly load truncates and refills it from the API's
export, so a contribution withdrawn at the source is gone from here within a day. It holds no user
id, no text and no pseudonym the API uses (the export pseudonym is derived with a separate key).

Revision ID: 0001
Revises:
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "facts",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("contributor", sa.String(40), nullable=False),
        sa.Column("role_id", sa.String(40), nullable=False),
        sa.Column("location", sa.String(60), nullable=False),
        sa.Column("experience_band", sa.String(8), nullable=False),
        sa.Column("period", sa.String(7), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("base_net", sa.BigInteger()),
        sa.Column("base_gross", sa.BigInteger()),
        sa.Column("company_id", sa.String(40)),
        sa.Column("industry", sa.String(40)),
        sa.Column("size_band", sa.String(12)),
        sa.Column("verification", sa.String(12), nullable=False, server_default="none"),
        sa.Column("loaded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_facts_role", "facts", ["role_id", "location"])
    op.create_table(
        "cell_state",
        sa.Column("state_key", sa.String(260), primary_key=True),
        sa.Column("members", postgresql.JSONB(), nullable=False),
        sa.Column("payloads", postgresql.JSONB(), nullable=False),
        sa.Column("cpi_base_month", sa.String(7)),
        sa.Column("published_version", sa.String(40), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "runs",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("version", sa.String(40)),
        sa.Column("published", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("held", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("dropped", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("facts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cells", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("moved_share", sa.Float()),
        sa.Column("note", sa.String(300)),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("runs")
    op.drop_table("cell_state")
    op.drop_index("ix_facts_role", table_name="facts")
    op.drop_table("facts")
