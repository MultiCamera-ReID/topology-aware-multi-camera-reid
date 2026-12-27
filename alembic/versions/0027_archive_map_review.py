"""Keep map review decisions and the most recent automatic check."""

from alembic import op

revision = "0027_archive_map_review"
down_revision = "0026_archive_map_search"


def upgrade():
    op.execute("""
        ALTER TABLE archive_map_updates
            ADD COLUMN protected text[] NOT NULL DEFAULT '{}',
            ADD COLUMN last_checked_at timestamptz
    """)


def downgrade():
    op.execute("""
        ALTER TABLE archive_map_updates
            DROP COLUMN protected,
            DROP COLUMN last_checked_at
    """)
