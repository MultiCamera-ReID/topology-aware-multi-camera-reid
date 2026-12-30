"""Persist opt-in indexed map updates and one checkpoint per camera pair."""

from alembic import op

revision = "0021_archive_map_updates"
down_revision = "0020_archive_map_generation"


def upgrade():
    op.execute("""
        ALTER TABLE archive_map_runs
            DROP CONSTRAINT archive_map_runs_pairs_total_check,
            ADD CHECK (pairs_total>=0),
            ADD COLUMN automatic_revision integer,
            ADD COLUMN sample_keys jsonb NOT NULL DEFAULT '{}';
        CREATE INDEX archive_map_automatic_run
            ON archive_map_runs(site_id,automatic_revision,created_at DESC)
            WHERE automatic_revision IS NOT NULL;
        CREATE TABLE archive_map_updates (
            site_id uuid PRIMARY KEY REFERENCES archive_sites(id) ON DELETE CASCADE,
            enabled boolean NOT NULL DEFAULT false,
            revision integer NOT NULL DEFAULT 0,
            camera_ids uuid[] NOT NULL DEFAULT '{}',
            lookback_hours integer NOT NULL DEFAULT 6
                CHECK (lookback_hours BETWEEN 1 AND 12),
            clocks_verified boolean NOT NULL DEFAULT false,
            rejected text[] NOT NULL DEFAULT '{}',
            status text,
            next_check_at timestamptz NOT NULL DEFAULT clock_timestamp()
        );
        CREATE INDEX archive_map_updates_due
            ON archive_map_updates(next_check_at) WHERE enabled;
        CREATE INDEX archive_segments_map_latest
            ON archive_segments(site_id,ends_at DESC) WHERE version='utc5-v1';
        CREATE TABLE archive_map_update_pairs (
            site_id uuid NOT NULL REFERENCES archive_sites(id) ON DELETE CASCADE,
            left_camera uuid NOT NULL,
            right_camera uuid NOT NULL,
            sample_key text NOT NULL,
            payload jsonb NOT NULL,
            updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY (site_id,left_camera,right_camera)
        );
    """)


def downgrade():
    op.execute("""
        DROP TABLE archive_map_update_pairs,archive_map_updates;
        DROP INDEX archive_segments_map_latest;
        DELETE FROM archive_map_runs WHERE automatic_revision IS NOT NULL;
        DROP INDEX archive_map_automatic_run;
        ALTER TABLE archive_map_runs
            DROP COLUMN automatic_revision,
            DROP COLUMN sample_keys,
            DROP CONSTRAINT archive_map_runs_pairs_total_check,
            ADD CHECK (pairs_total>=1);
    """)
