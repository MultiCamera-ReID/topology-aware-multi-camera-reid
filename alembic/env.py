"""Alembic migration environment."""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from app.storage.database import get_settings
from app.storage.migration_checks import migration_checks
from app.storage.recordings import metadata as target_metadata
from sqlalchemy import engine_from_config, pool

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


def run_migrations_offline() -> None:
    """Run migrations without creating a database connection."""
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against the configured database."""
    connectable = engine_from_config(
        {"sqlalchemy.url": get_settings().database_url},
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        include, validate = migration_checks(connection, target_metadata)
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include,
            process_revision_directives=validate,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
