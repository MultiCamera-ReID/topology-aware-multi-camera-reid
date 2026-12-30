"""Separate operator search permission and ownership of private search plans."""

from alembic import op

revision = "0033_search_access"
down_revision = "0032_operator_cameras"
branch_labels = depends_on = None


def upgrade():
    op.execute(
        "ALTER TABLE local_accounts "
        "ADD COLUMN can_search boolean NOT NULL DEFAULT false"
    )
    op.execute(
        "ALTER TABLE archive_processing_plans "
        "ADD COLUMN local_owner text REFERENCES local_accounts(username)"
    )


def downgrade():
    op.execute("ALTER TABLE archive_processing_plans DROP COLUMN local_owner")
    op.execute("ALTER TABLE local_accounts DROP COLUMN can_search")
