"""Run-scoped immutable map workspaces."""

from alembic import op

revision = "0005_maps"
down_revision = "0004_semantic"


def upgrade():
    op.execute("""CREATE TABLE map_plans (
        run_id text REFERENCES runs(id) ON DELETE CASCADE,
        id text, png bytea NOT NULL, PRIMARY KEY(run_id,id))""")
    for table in ("map_revisions", "map_results"):
        op.execute(f"""CREATE TABLE {table} (
            run_id text REFERENCES runs(id) ON DELETE CASCADE,
            id text, payload jsonb NOT NULL, created timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY(run_id,id))""")


def downgrade():
    for table in ("map_results", "map_revisions", "map_plans"):
        op.drop_table(table)
