"""Row-Level Security and data-boundary policies; call from a migration after creating a table.

- ``tenant_isolation``: the row's ``tenant_id`` equals ``app.tenant_id`` (``public`` for public
  content and contributions, the managing organisation's id for employer data).
- ``no_stats``: a RESTRICTIVE policy that hides individual-data tables from sessions whose
  ``app.scope`` is ``stats`` (the public statistics path reads ``aggregate_cells`` only).
- ``link_only``: ``contributor_links`` is readable only in a ``link`` scoped session.

``app.bypass_rls`` guards against forgotten tenant filters in application code; it is not a
security boundary against SQL injection: only :func:`shafaf_api.db.system_session` sets it.
"""

from alembic import op

TENANT = (
    "tenant_id = current_setting('app.tenant_id', true) "
    "OR current_setting('app.bypass_rls', true) = 'on'"
)
NOT_STATS = "coalesce(current_setting('app.scope', true), '') <> 'stats'"
LINK_ONLY = (
    "current_setting('app.scope', true) = 'link' OR current_setting('app.bypass_rls', true) = 'on'"
)


def enable_rls(table: str, *, individual: bool = False, public_read: str | None = None) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY tenant_isolation ON {table} USING ({TENANT}) WITH CHECK ({TENANT})")
    if public_read:
        op.execute(f"CREATE POLICY public_read ON {table} FOR SELECT USING ({public_read})")
    if individual:
        op.execute(f"CREATE POLICY no_stats ON {table} AS RESTRICTIVE USING ({NOT_STATS})")


def enable_link_only(table: str) -> None:
    enable_rls(table, individual=True)
    op.execute(
        f"CREATE POLICY link_only ON {table} AS RESTRICTIVE USING ({LINK_ONLY}) WITH CHECK (true)"
    )


def disable_rls(table: str) -> None:
    for policy in ("tenant_isolation", "public_read", "no_stats", "link_only"):
        op.execute(f"DROP POLICY IF EXISTS {policy} ON {table}")
    op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
