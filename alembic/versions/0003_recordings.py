"""Attach recording sessions to existing runs without modifying predictions."""

import sqlalchemy as sa
from alembic import op
from app.storage import recordings as rec
from app.storage.legacy_run_schema import runs

revision = "0003_recordings"
down_revision = "0002_phase7"


def upgrade():
    db = op.get_bind()
    rec.metadata.create_all(db, tables=rec.tables, checkfirst=False)
    rows = db.execute(sa.select(runs.c.id, runs.c.payload)).all()
    for row in sorted(rows, key=lambda item: bool(item.payload.get("parent_id"))):
        rec.bind_run(db, row.id, row.payload)


def downgrade():
    rec.metadata.drop_all(op.get_bind(), tables=rec.tables, checkfirst=False)
