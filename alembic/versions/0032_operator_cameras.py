"""Explicit camera grants for local operators."""

from alembic import op

revision = "0032_operator_cameras"
down_revision = "0031_local_access"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE local_camera_grants (
            username text NOT NULL REFERENCES local_accounts ON DELETE CASCADE,
            site_id uuid NOT NULL,
            camera_id uuid NOT NULL,
            PRIMARY KEY (username,site_id,camera_id),
            FOREIGN KEY (site_id,camera_id)
                REFERENCES archive_cameras(site_id,id) ON DELETE CASCADE
        )
    """)


def downgrade():
    op.execute(
        "DELETE FROM local_sessions WHERE username IN "
        "(SELECT username FROM local_accounts WHERE role='operator')"
    )
    op.execute("DROP TABLE local_camera_grants")
