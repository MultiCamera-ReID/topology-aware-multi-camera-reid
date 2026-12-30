"""Add per-site archive cache budgets and retention policy."""

from alembic import op

revision = "0014_archive_cache_policy"
down_revision = "0013_background_indexing"


def upgrade():
    op.execute("""
        CREATE TABLE archive_cache_policies (
            site_id uuid PRIMARY KEY REFERENCES archive_sites(id) ON DELETE CASCADE,
            max_bytes bigint NOT NULL DEFAULT 10737418240
                CHECK(max_bytes BETWEEN 67108864 AND 1099511627776),
            max_age interval NOT NULL DEFAULT interval '30 days'
                CHECK(max_age BETWEEN interval '1 day' AND interval '365 days'),
            crop_retention interval NOT NULL DEFAULT interval '30 days'
                CHECK(crop_retention BETWEEN interval '1 day' AND interval '365 days'),
            updated_at timestamptz NOT NULL DEFAULT clock_timestamp()
        );
        INSERT INTO archive_cache_policies(site_id)
        SELECT id FROM archive_sites;
        ALTER TABLE archive_feature_work
            ADD COLUMN last_accessed timestamptz NOT NULL DEFAULT clock_timestamp();
        CREATE TABLE archive_cache_samples (
            site_id uuid NOT NULL REFERENCES archive_sites(id) ON DELETE CASCADE,
            sampled_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            vector_bytes bigint NOT NULL CHECK(vector_bytes >= 0),
            crop_bytes bigint NOT NULL CHECK(crop_bytes >= 0),
            PRIMARY KEY(site_id, sampled_at)
        );
        CREATE TABLE archive_cache_file_deletions (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            site_id uuid NOT NULL REFERENCES archive_sites(id) ON DELETE CASCADE,
            locator text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            attempts integer NOT NULL DEFAULT 0,
            last_error text,
            UNIQUE(site_id, locator)
        );
    """)


def downgrade():
    op.execute("""
        ALTER TABLE archive_feature_work DROP COLUMN last_accessed;
        DROP TABLE archive_cache_file_deletions;
        DROP TABLE archive_cache_samples;
        DROP TABLE archive_cache_policies;
    """)
