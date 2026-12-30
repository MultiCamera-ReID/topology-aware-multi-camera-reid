"""Persist validated prompt interpretation with on-demand plans."""

from alembic import op

revision = "0011_prompt_interpretations"
down_revision = "0010_on_demand_work"


def upgrade():
    op.execute(
        """
        ALTER TABLE archive_processing_plans
            ADD COLUMN original_prompt text,
            ADD COLUMN interpretation jsonb,
            ADD COLUMN topology_revision integer
                CHECK(topology_revision IS NULL OR topology_revision >= 0)
        """
    )


def downgrade():
    op.execute(
        "ALTER TABLE archive_processing_plans DROP COLUMN topology_revision, "
        "DROP COLUMN interpretation, DROP COLUMN original_prompt"
    )
