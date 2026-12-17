"""Scores computed with the seed's guessed item parameters do not call themselves calibrated.

The number itself stays, because people have already seen it; only the claim goes. A score whose
questions really were calibrated (an applied proposal exists for each) keeps its mark.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-25
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SELECT set_config('app.bypass_rls', 'on', true)")  # these tables force row security
    op.execute(
        """
        UPDATE tavan_grader.scores s
        SET calibrated = false,
            sections = (
                SELECT coalesce(jsonb_agg(
                    CASE WHEN part ? 'calibrated' THEN part || '{"calibrated": false}' ELSE part END
                    ORDER BY place), '[]'::jsonb)
                FROM jsonb_array_elements(s.sections) WITH ORDINALITY AS p(part, place)
            )
        WHERE s.calibrated AND EXISTS (
            SELECT 1 FROM jsonb_array_elements(s.items) AS e(entry)
            WHERE coalesce((entry ->> 'excluded')::boolean, false) = false
              AND NOT EXISTS (
                SELECT 1 FROM tavan_grader.calibrations c
                WHERE c.item_id = entry ->> 'item_id'
                  AND c.version = (entry ->> 'item_version')::int AND c.status = 'applied'
              )
        )
        """
    )
    op.execute("SELECT set_config('app.bypass_rls', 'off', true)")


def downgrade() -> None:
    """Nothing to restore: the removed mark was not true."""
