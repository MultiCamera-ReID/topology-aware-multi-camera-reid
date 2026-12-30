"""Persist bounded map-generation reviews and resumable camera-pair work."""

from alembic import op

revision = "0020_archive_map_generation"
down_revision = "0019_archive_media_sizes"


def upgrade():
    op.execute("""
        CREATE TABLE archive_map_runs (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            site_id uuid NOT NULL REFERENCES archive_sites(id) ON DELETE CASCADE,
            state text NOT NULL CHECK (state IN
                ('review','queued','running','paused','completed','failed','cancelled')),
            scope jsonb NOT NULL,
            sample jsonb NOT NULL,
            review jsonb NOT NULL,
            result jsonb,
            pairs_done integer NOT NULL DEFAULT 0 CHECK (pairs_done>=0),
            pairs_total integer NOT NULL CHECK (pairs_total>=1),
            error text,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            expires_at timestamptz NOT NULL
        );
        CREATE UNIQUE INDEX archive_map_one_active ON archive_map_runs(site_id)
            WHERE state IN ('queued','running','paused');
        CREATE INDEX archive_map_expiry ON archive_map_runs(expires_at);
        CREATE TABLE archive_map_pair_results (
            run_id uuid NOT NULL REFERENCES archive_map_runs(id) ON DELETE CASCADE,
            pair_index integer NOT NULL,
            payload jsonb NOT NULL,
            PRIMARY KEY(run_id,pair_index)
        );
    """)


def downgrade():
    op.execute("DROP TABLE archive_map_pair_results,archive_map_runs")
