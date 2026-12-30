"""Persistent on-demand work plans, subscribers, and worker fences."""

from alembic import op

revision = "0010_on_demand_work"
down_revision = "0009_site_topology"


def upgrade():
    op.execute(
        "ALTER TABLE archive_feature_work "
        "DROP CONSTRAINT archive_feature_work_state_check"
    )
    op.execute(
        """ALTER TABLE archive_feature_work ADD CONSTRAINT
        archive_feature_work_state_check CHECK(state IN
        ('pending','leased','partial','complete','failed','evicted','blocked'))"""
    )
    op.execute(
        """
        ALTER TABLE archive_feature_work
            ADD COLUMN queued_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            ADD COLUMN priority smallint NOT NULL DEFAULT 0
                CHECK(priority BETWEEN -10 AND 10),
            ADD COLUMN lease_owner text
        """
    )
    op.execute(
        """
        ALTER TABLE archive_attempts
            ADD COLUMN finished_at timestamptz,
            ADD COLUMN worker_id text,
            ADD COLUMN outcome text CHECK(outcome IN
                ('completed','failed','lease_expired')),
            ADD COLUMN error_text text
        """
    )
    op.execute(
        """
        CREATE TABLE archive_processing_plans (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            site_id uuid NOT NULL REFERENCES archive_sites(id),
            scope jsonb NOT NULL CHECK(jsonb_typeof(scope)='object'),
            expires_at timestamptz NOT NULL,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE(site_id,id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE archive_processing_requests (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            site_id uuid NOT NULL,
            plan_id uuid NOT NULL,
            idempotency_key text NOT NULL,
            state text NOT NULL DEFAULT 'queued' CHECK(state IN
                ('queued','running','paused','partial','completed','failed','cancelled')),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            finished_at timestamptz,
            UNIQUE(site_id,id), UNIQUE(site_id,idempotency_key),
            FOREIGN KEY(site_id,plan_id)
                REFERENCES archive_processing_plans(site_id,id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE archive_request_work (
            site_id uuid NOT NULL,
            request_id uuid NOT NULL,
            work_id uuid NOT NULL,
            active boolean NOT NULL DEFAULT true,
            attached_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(request_id,work_id),
            FOREIGN KEY(site_id,request_id)
                REFERENCES archive_processing_requests(site_id,id),
            FOREIGN KEY(site_id,work_id)
                REFERENCES archive_feature_work(site_id,id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE archive_work_dependencies (
            site_id uuid NOT NULL,
            work_id uuid NOT NULL,
            prerequisite_work_id uuid NOT NULL,
            CHECK(work_id <> prerequisite_work_id),
            PRIMARY KEY(work_id,prerequisite_work_id),
            FOREIGN KEY(site_id,work_id)
                REFERENCES archive_feature_work(site_id,id),
            FOREIGN KEY(site_id,prerequisite_work_id)
                REFERENCES archive_feature_work(site_id,id)
        )
        """
    )
    op.execute(
        "CREATE INDEX archive_request_work_active "
        "ON archive_request_work(work_id) WHERE active"
    )
    op.execute(
        "CREATE INDEX archive_work_ready_queue "
        "ON archive_feature_work(priority DESC,queued_at,id) "
        "WHERE state IN ('pending','partial','failed','evicted','leased')"
    )


def downgrade():
    op.execute("DROP INDEX archive_work_ready_queue")
    op.execute("DROP INDEX archive_request_work_active")
    op.execute("DROP TABLE archive_work_dependencies")
    op.execute("DROP TABLE archive_request_work")
    op.execute("DROP TABLE archive_processing_requests")
    op.execute("DROP TABLE archive_processing_plans")
    op.execute(
        "ALTER TABLE archive_feature_work "
        "DROP CONSTRAINT archive_feature_work_state_check"
    )
    op.execute(
        """ALTER TABLE archive_feature_work ADD CONSTRAINT
        archive_feature_work_state_check CHECK(state IN
        ('pending','leased','partial','complete','failed','evicted'))"""
    )
    op.execute(
        "ALTER TABLE archive_attempts DROP COLUMN error_text, "
        "DROP COLUMN worker_id, DROP COLUMN outcome, DROP COLUMN finished_at"
    )
    op.execute(
        "ALTER TABLE archive_feature_work DROP COLUMN lease_owner, "
        "DROP COLUMN priority, DROP COLUMN queued_at"
    )
