"""Persist site and camera indexing controls."""

from alembic import op

revision = "0023_archive_index_pauses"
down_revision = "0022_automatic_archive_indexing"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE archive_sites ADD COLUMN indexing_paused boolean NOT NULL DEFAULT false;
        CREATE TABLE archive_index_camera_pauses (
            site_id uuid NOT NULL,
            camera_id uuid NOT NULL,
            PRIMARY KEY (site_id,camera_id),
            FOREIGN KEY (site_id,camera_id)
                REFERENCES archive_cameras(site_id,id) ON DELETE CASCADE
        );
        INSERT INTO archive_index_camera_pauses(site_id,camera_id)
        SELECT DISTINCT site_id,camera_id FROM archive_index_schedules
        WHERE automatic AND state='paused';
    """)


def downgrade():
    op.execute("""
        DROP TABLE archive_index_camera_pauses;
        ALTER TABLE archive_sites DROP COLUMN indexing_paused;
    """)
