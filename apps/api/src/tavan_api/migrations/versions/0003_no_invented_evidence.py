"""The seed wrote an expert panel that never met, guessed item parameters and a reviewer who does not
exist. Rows already seeded are corrected; a panel entered through ``/ops/tests/{id}/cut-scores`` and
parameters from a real calibration stay.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-25
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

# the three pairs the seed gave by difficulty; a fit from real answers never lands on them exactly
GUESSED = "(irt_a, irt_b) IN ((1.0, -1.0), (1.1, 0.0), (1.2, 1.0))"


def upgrade() -> None:
    op.execute("SELECT set_config('app.bypass_rls', 'on', true)")  # these tables force row security
    op.execute("UPDATE tavan_api.test_versions SET angoff = NULL WHERE angoff ->> 'note' = 'seed panel'")
    op.execute(
        "UPDATE tavan_api.items SET irt_a = NULL, irt_b = NULL "
        f"WHERE tenant_id = 'library' AND author_id = 'tavan-content' AND {GUESSED}"
    )
    op.execute(
        "UPDATE tavan_api.items SET reviewed_by = NULL, author_id = 'tavan-seed', origin = 'seed' "
        "WHERE tenant_id = 'library' AND author_id = 'tavan-content' AND reviewed_by = 'tavan-content-2'"
    )
    op.execute("SELECT set_config('app.bypass_rls', 'off', true)")


def downgrade() -> None:
    """Nothing to restore: the removed values were not true."""
