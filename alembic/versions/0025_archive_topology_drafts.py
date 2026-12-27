"""Store one explicitly saved map draft per site."""

from alembic import op

revision = "0025_archive_topology_drafts"
down_revision = "0024_archive_index_resets"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE archive_topology_drafts (
            site_id uuid PRIMARY KEY REFERENCES archive_sites(id) ON DELETE CASCADE,
            version integer NOT NULL CHECK (version > 0),
            base_revision integer NOT NULL CHECK (base_revision >= 0),
            edges jsonb NOT NULL,
            layout jsonb NOT NULL,
            updated_at timestamptz NOT NULL DEFAULT clock_timestamp()
        )
    """)


def downgrade():
    op.execute("DROP TABLE archive_topology_drafts")
