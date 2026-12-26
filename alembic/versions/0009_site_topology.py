"""Immutable, optimistic site topology snapshots."""

from alembic import op

revision = "0009_site_topology"
down_revision = "0008_archive_discovery"


def upgrade():
    op.execute(
        """
        CREATE TABLE archive_topology_revisions (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            site_id uuid NOT NULL REFERENCES archive_sites(id),
            revision integer NOT NULL CHECK(revision > 0),
            edges jsonb NOT NULL CHECK(jsonb_typeof(edges)='array'),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE(site_id,revision), UNIQUE(site_id,id)
        )
        """
    )
    op.execute(
        """
        CREATE FUNCTION archive_frozen_topology() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Publish a new topology revision';
        END $$
        """
    )
    op.execute(
        """CREATE TRIGGER archive_topology_immutable
        BEFORE UPDATE OR DELETE ON archive_topology_revisions
        FOR EACH ROW EXECUTE FUNCTION archive_frozen_topology()"""
    )


def downgrade():
    op.execute("DROP TRIGGER archive_topology_immutable ON archive_topology_revisions")
    op.execute("DROP FUNCTION archive_frozen_topology()")
    op.execute("DROP TABLE archive_topology_revisions")
