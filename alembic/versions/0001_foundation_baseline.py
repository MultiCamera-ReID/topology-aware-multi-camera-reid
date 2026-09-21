"""Establish the initial migration baseline without domain tables."""

from collections.abc import Sequence

from alembic import op


revision: str = "0001_foundation_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Mark the foundation migration as applied."""


def downgrade() -> None:
    """Remove the foundation migration marker."""
