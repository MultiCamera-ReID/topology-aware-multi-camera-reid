"""Resumable guided imports and opt-in discovery state."""

from alembic import op

revision = "0015_guided_archive"
down_revision = "0014_archive_cache_policy"


def upgrade():
    op.execute("""
        CREATE TABLE archive_import_jobs (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            site_id uuid NOT NULL,
            source_id uuid NOT NULL,
            items jsonb NOT NULL,
            item_count integer NOT NULL CHECK (item_count BETWEEN 1 AND 100),
            done integer NOT NULL DEFAULT 0 CHECK (done BETWEEN 0 AND item_count),
            failures jsonb NOT NULL DEFAULT '{}',
            waiting_reason text,
            retry_after timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            created_at timestamptz NOT NULL DEFAULT now(),
            FOREIGN KEY (site_id,source_id) REFERENCES archive_sources(site_id,id)
        )
    """)
    op.execute("""
        CREATE INDEX archive_import_ready ON archive_import_jobs(updated_at,id)
        WHERE done < item_count
    """)
    op.execute("""
        CREATE TABLE archive_discovery_settings (
            site_id uuid NOT NULL,
            source_id uuid PRIMARY KEY,
            enabled boolean NOT NULL DEFAULT false,
            cursor_path text,
            next_scan timestamptz NOT NULL DEFAULT now(),
            summary jsonb NOT NULL DEFAULT '{}',
            probe jsonb,
            probe_result jsonb,
            FOREIGN KEY (site_id,source_id) REFERENCES archive_sources(site_id,id)
        )
    """)


def downgrade():
    op.execute("DROP TABLE archive_discovery_settings")
    op.execute("DROP TABLE archive_import_jobs")
