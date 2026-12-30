"""Persist English search-plan conversation turns."""

from alembic import op

revision = "0012_conversation_turns"
down_revision = "0011_prompt_interpretations"


def upgrade():
    op.execute(
        "ALTER TABLE archive_processing_plans "
        "ADD COLUMN prompt_turns jsonb NOT NULL DEFAULT '[]'::jsonb"
    )
    op.execute(
        """UPDATE archive_processing_plans
        SET prompt_turns=jsonb_build_array(jsonb_build_object(
            'role','user','prompt',original_prompt))
        WHERE original_prompt IS NOT NULL"""
    )
    op.execute(
        "ALTER TABLE archive_processing_plans ADD CONSTRAINT "
        "archive_processing_plans_prompt_turns_array "
        "CHECK(jsonb_typeof(prompt_turns)='array')"
    )


def downgrade():
    op.execute(
        "ALTER TABLE archive_processing_plans DROP CONSTRAINT "
        "archive_processing_plans_prompt_turns_array"
    )
    op.execute("ALTER TABLE archive_processing_plans DROP COLUMN prompt_turns")
