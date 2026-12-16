"""Row-Level Security for tenant tables (handbook §6.6); call from a migration after creating one.

``app.bypass_rls`` is a guard against forgotten tenant filters in application code, not a security
boundary against SQL injection: only :func:`tavan_grader.db.system_session` sets it. Tables that hold
library content readable by everyone (tests, library items, role templates) also let any tenant
*read* rows whose ``tenant_id`` is ``library``; only a system session writes them.
"""

from alembic import op

POLICY = (
    "tenant_id = current_setting('app.tenant_id', true) "
    "OR current_setting('app.bypass_rls', true) = 'on'"
)
READ_LIBRARY = "(" + POLICY + ") OR tenant_id = 'library'"


def enable_rls(table: str, *, library_readable: bool = False) -> None:
    using = READ_LIBRARY if library_readable else POLICY
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY tenant_isolation ON {table} USING ({using}) WITH CHECK ({POLICY})")


def disable_rls(table: str) -> None:
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
    op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
