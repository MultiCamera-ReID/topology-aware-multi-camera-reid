"""Explicit site classification for operator vs demo/QA visibility."""

from alembic import op

revision = "0030_archive_site_classification"
down_revision = "0029_investigation_metadata"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE archive_sites
        ADD COLUMN site_kind varchar(16) NOT NULL DEFAULT 'standard'
        CHECK (site_kind IN ('standard', 'demo', 'qa'))
    """)


def downgrade():
    op.execute("ALTER TABLE archive_sites DROP COLUMN site_kind")
