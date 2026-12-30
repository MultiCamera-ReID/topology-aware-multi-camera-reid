"""Store approved investigation scopes and reviewed visit metadata."""

from alembic import op

revision = "0017_reviewed_journeys"
down_revision = "0016_topology_layout"


def upgrade():
    op.execute("""
        CREATE TABLE archive_journeys (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            site_id uuid NOT NULL,
            request_id uuid NOT NULL,
            reference_media_id uuid NOT NULL,
            anchor_scope jsonb NOT NULL,
            scope jsonb NOT NULL,
            timezone text NOT NULL,
            result jsonb,
            decisions jsonb NOT NULL DEFAULT '{}'::jsonb,
            version integer NOT NULL DEFAULT 0,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            reviewed_at timestamptz,
            expires_at timestamptz NOT NULL,
            FOREIGN KEY (site_id,request_id)
                REFERENCES archive_processing_requests(site_id,id) ON DELETE CASCADE
        )
    """)
    op.execute("""
        CREATE INDEX archive_journeys_request
            ON archive_journeys(site_id,request_id,reviewed_at)
    """)
    op.execute(
        "CREATE INDEX archive_journeys_expiry ON archive_journeys(site_id,expires_at)"
    )


def downgrade():
    op.execute("DROP TABLE archive_journeys")
