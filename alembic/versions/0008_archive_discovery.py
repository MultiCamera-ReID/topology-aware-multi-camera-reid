"""Track source file signatures for incremental discovery."""

from alembic import op

revision = "0008_archive_discovery"
down_revision = "0007_archive_features"


def upgrade():
    op.execute(
        """ALTER TABLE archive_recording_revisions
        ADD CONSTRAINT archive_recording_revisions_source_owner
        UNIQUE(site_id,recording_id,source_id,id)"""
    )
    op.execute(
        """
        CREATE TABLE archive_source_files (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            site_id uuid NOT NULL REFERENCES archive_sites(id),
            source_id uuid NOT NULL,
            recording_id uuid NOT NULL,
            external_key text NOT NULL,
            file_bytes bigint NOT NULL CHECK(file_bytes >= 0),
            modified_ns bigint NOT NULL CHECK(modified_ns >= 0),
            fingerprint text NOT NULL CHECK(fingerprint ~ '^[a-f0-9]{64}$'),
            revision_id uuid NOT NULL,
            checked_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE(site_id,id),
            UNIQUE(site_id,source_id,external_key),
            FOREIGN KEY(site_id,recording_id,source_id)
                REFERENCES archive_recordings(site_id,id,source_id),
            FOREIGN KEY(site_id,recording_id,source_id,revision_id)
                REFERENCES archive_recording_revisions(
                    site_id,recording_id,source_id,id
                )
        )
        """
    )
    op.execute(
        "CREATE INDEX archive_source_files_revision "
        "ON archive_source_files(site_id,revision_id)"
    )


def downgrade():
    op.execute("DROP TABLE archive_source_files")
    op.execute(
        "ALTER TABLE archive_recording_revisions "
        "DROP CONSTRAINT IF EXISTS archive_recording_revisions_source_owner"
    )
