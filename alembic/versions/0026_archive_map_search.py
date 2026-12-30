"""Persist the site's explicit choice of published map for new searches."""

from alembic import op

revision = "0026_archive_map_search"
down_revision = "0025_archive_topology_drafts"


def upgrade():
    op.execute("""
        CREATE TABLE archive_map_search (
            site_id uuid PRIMARY KEY REFERENCES archive_sites(id) ON DELETE CASCADE,
            revision integer CHECK (revision > 0),
            version integer NOT NULL CHECK (version > 0),
            FOREIGN KEY (site_id, revision)
                REFERENCES archive_topology_revisions(site_id, revision)
        )
    """)


def downgrade():
    op.execute("DROP TABLE archive_map_search")
