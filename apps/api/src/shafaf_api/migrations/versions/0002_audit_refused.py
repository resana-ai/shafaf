"""An audit entry that Core refused for good keeps that mark, so the operator can see and count it.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("audit_records", sa.Column("refused", sa.String(length=20), nullable=True))
    op.create_index(
        "ix_audit_records_refused",
        "audit_records",
        ["refused"],
        postgresql_where=sa.text("refused IS NOT NULL"),
    )
    op.create_index(
        "ix_audit_records_waiting",
        "audit_records",
        ["created_at"],
        postgresql_where=sa.text("forwarded_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_audit_records_waiting", table_name="audit_records")
    op.drop_index("ix_audit_records_refused", table_name="audit_records")
    op.drop_column("audit_records", "refused")
