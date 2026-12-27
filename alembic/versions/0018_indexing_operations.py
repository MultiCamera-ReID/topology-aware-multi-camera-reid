"""Keep completed schedules and track cache maintenance outcomes."""

from alembic import op

revision = "0018_indexing_operations"
down_revision = "0017_reviewed_journeys"


def upgrade():
    op.execute("""
        ALTER TABLE archive_index_schedules
            DROP CONSTRAINT archive_index_schedules_site_id_camera_id_source_id_key;
        CREATE UNIQUE INDEX archive_index_schedules_live
            ON archive_index_schedules(site_id,camera_id,source_id)
            WHERE state <> 'completed';
        ALTER TABLE archive_cache_file_deletions
            ADD COLUMN retry_after timestamptz NOT NULL DEFAULT clock_timestamp();
        CREATE INDEX archive_cache_deletions_due
            ON archive_cache_file_deletions(site_id,retry_after,id);
        ALTER TABLE archive_cache_policies ADD COLUMN rolling_days integer
            CHECK (rolling_days BETWEEN 1 AND 365);
        CREATE TABLE archive_cache_outcomes (
            site_id uuid PRIMARY KEY REFERENCES archive_sites(id) ON DELETE CASCADE,
            ran_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            summary jsonb NOT NULL
        );
    """)


def downgrade():
    # Preserve the schedules. PostgreSQL rejects a downgrade with duplicate
    # historical schedules until the operator resolves the old uniqueness rule.
    op.execute("""
        ALTER TABLE archive_index_schedules ADD UNIQUE(site_id,camera_id,source_id);
        DROP INDEX archive_index_schedules_live;
        DROP TABLE archive_cache_outcomes;
        ALTER TABLE archive_cache_policies DROP COLUMN rolling_days;
        DROP INDEX archive_cache_deletions_due;
        ALTER TABLE archive_cache_file_deletions DROP COLUMN retry_after;
    """)
