"""Keep explicit camera reset intent separate from routine cache eviction."""

from alembic import op

revision = "0024_archive_index_resets"
down_revision = "0023_archive_index_pauses"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE archive_index_resets (
            site_id uuid NOT NULL,
            camera_id uuid NOT NULL,
            held boolean NOT NULL,
            reviewed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY (site_id,camera_id),
            FOREIGN KEY (site_id,camera_id) REFERENCES archive_cameras(site_id,id)
                ON DELETE CASCADE
        )
    """)


def downgrade():
    op.execute("DROP TABLE archive_index_resets")
