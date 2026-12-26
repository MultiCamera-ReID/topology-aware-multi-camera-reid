"""Add opt-in per-camera background indexing schedules."""

from alembic import op

revision = "0013_background_indexing"
down_revision = "0012_conversation_turns"


def upgrade():
    op.execute(
        """
        CREATE TABLE archive_index_schedules (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            site_id uuid NOT NULL REFERENCES archive_sites(id) ON DELETE CASCADE,
            camera_id uuid NOT NULL,
            source_id uuid NOT NULL,
            start_after timestamptz NOT NULL,
            end_before timestamptz NOT NULL,
            mode text NOT NULL DEFAULT 'continuous'
                CHECK(mode IN ('continuous','hybrid')),
            state text NOT NULL DEFAULT 'active'
                CHECK(state IN ('active','paused','completed','failed')),
            cursor_at timestamptz NOT NULL,
            last_error text,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            FOREIGN KEY(site_id,camera_id)
                REFERENCES archive_cameras(site_id,id) ON DELETE CASCADE,
            FOREIGN KEY(site_id,source_id)
                REFERENCES archive_sources(site_id,id) ON DELETE CASCADE,
            CHECK(start_after < end_before),
            CHECK(cursor_at >= start_after AND cursor_at <= end_before),
            UNIQUE(site_id,camera_id,source_id)
        );
        CREATE INDEX archive_index_schedules_active
            ON archive_index_schedules(site_id,state,cursor_at)
            WHERE state='active';
        ALTER TABLE archive_processing_requests
            ADD COLUMN schedule_id uuid REFERENCES archive_index_schedules(id)
                ON DELETE SET NULL;
        ALTER TABLE archive_feature_work
            ADD COLUMN queue_class smallint NOT NULL DEFAULT 0
            CHECK(queue_class IN (0,1));
        """
    )


def downgrade():
    op.execute(
        """
        UPDATE archive_request_work rw SET active=false
        FROM archive_processing_requests q
        WHERE q.id=rw.request_id AND q.schedule_id IS NOT NULL;
        ALTER TABLE archive_processing_requests DROP COLUMN schedule_id;
        ALTER TABLE archive_feature_work DROP COLUMN queue_class;
        DROP TABLE archive_index_schedules;
        """
    )
