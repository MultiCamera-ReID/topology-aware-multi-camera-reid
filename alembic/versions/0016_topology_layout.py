"""Store diagram positions with immutable site topology revisions."""

from alembic import op

revision = "0016_topology_layout"
down_revision = "0015_guided_archive"


def upgrade():
    op.execute("""
        ALTER TABLE archive_topology_revisions
        ADD COLUMN layout jsonb NOT NULL DEFAULT '{}'::jsonb
    """)


def downgrade():
    op.execute("ALTER TABLE archive_topology_revisions DROP COLUMN layout")
