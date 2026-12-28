"""Site-shared History labels and pins, separate from search evidence."""

from alembic import op

revision = "0029_investigation_metadata"
down_revision = "0028_search_replay"


def upgrade():
    op.execute("""
        CREATE TABLE archive_investigation_metadata (
            site_id uuid NOT NULL,
            request_id uuid NOT NULL,
            name text CHECK (name IS NULL OR length(name) BETWEEN 1 AND 100),
            pinned boolean NOT NULL DEFAULT false,
            version bigint NOT NULL DEFAULT 1 CHECK (version > 0),
            PRIMARY KEY (site_id, request_id),
            FOREIGN KEY (site_id, request_id)
                REFERENCES archive_processing_requests(site_id, id) ON DELETE CASCADE
        )
    """)


def downgrade():
    op.execute("DROP TABLE archive_investigation_metadata")
