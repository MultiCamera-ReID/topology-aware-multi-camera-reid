"""Bounded result references on the existing site-scoped request."""

from alembic import op

revision = "0028_search_replay"
down_revision = "0027_archive_map_review"


def upgrade():
    op.execute("""
        ALTER TABLE archive_processing_requests
            ADD COLUMN result_refs jsonb,
            ADD COLUMN review_expires_at timestamptz,
            ADD CONSTRAINT bounded_result_refs CHECK (
                result_refs IS NULL OR (
                    jsonb_typeof(result_refs) = 'array'
                    AND jsonb_array_length(result_refs) <= 100
                    AND review_expires_at IS NOT NULL
                )
            )
    """)


def downgrade():
    op.execute("""
        ALTER TABLE archive_processing_requests
            DROP COLUMN result_refs, DROP COLUMN review_expires_at
    """)
