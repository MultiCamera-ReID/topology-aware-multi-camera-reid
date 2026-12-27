"""Measure managed preview bytes without walking the volume on UI reads."""

from alembic import op

revision = "0019_archive_media_sizes"
down_revision = "0018_indexing_operations"


def upgrade():
    op.execute("""
        ALTER TABLE archive_media ADD COLUMN file_bytes bigint CHECK (file_bytes >= 0);
        CREATE INDEX archive_media_needs_size ON archive_media(site_id,id)
            WHERE file_bytes IS NULL;
    """)


def downgrade():
    op.execute("DROP INDEX archive_media_needs_size")
    op.execute("ALTER TABLE archive_media DROP COLUMN file_bytes")
