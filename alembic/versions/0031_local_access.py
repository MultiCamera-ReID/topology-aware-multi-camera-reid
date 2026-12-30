"""Local credentials, revocable sessions and access events."""

from alembic import op

revision = "0031_local_access"
down_revision = "0030_archive_site_classification"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE local_accounts (
            username text PRIMARY KEY,
            password_hash text NOT NULL,
            role text NOT NULL CHECK (role IN ('admin','operator')),
            enabled boolean NOT NULL DEFAULT true
        );
        CREATE TABLE local_sessions (
            digest text PRIMARY KEY,
            username text NOT NULL REFERENCES local_accounts ON DELETE CASCADE,
            expires_at timestamptz NOT NULL
        );
        CREATE TABLE local_access_events (
            id bigserial PRIMARY KEY,
            occurred_at timestamptz NOT NULL DEFAULT now(),
            actor text NOT NULL,
            action text NOT NULL,
            outcome text NOT NULL
        );
    """)


def downgrade():
    op.execute("DROP TABLE local_access_events, local_sessions, local_accounts")
