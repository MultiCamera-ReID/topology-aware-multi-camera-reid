"""Distinguish automatic archive schedules from operator-created schedules."""

from alembic import op

revision = "0022_automatic_archive_indexing"
down_revision = "0021_archive_map_updates"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE archive_index_schedules
        ADD COLUMN automatic boolean NOT NULL DEFAULT false
    """)


def downgrade():
    op.execute("ALTER TABLE archive_index_schedules DROP COLUMN automatic")
