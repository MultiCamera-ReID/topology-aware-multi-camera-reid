"""Run-scoped domain tables. Preserve the shared vector extension on rollback."""

from alembic import op
from app.storage.legacy_run_schema import metadata

revision = "0002_phase7"
down_revision = "0001_foundation_baseline"


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    metadata.create_all(op.get_bind(), checkfirst=False)


def downgrade():
    metadata.drop_all(op.get_bind(), checkfirst=False)
