"""SQLAlchemy engine, session, and metadata boundaries."""

from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import MetaData, create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import ProjectSettings, load_settings


class Base(DeclarativeBase):
    """Base class for reviewed application database models."""


metadata = MetaData()
Base.metadata = metadata


@lru_cache(maxsize=1)
def get_settings() -> ProjectSettings:
    """Load settings once for the current process."""
    return load_settings()


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Create the engine without opening a database connection immediately."""
    settings = get_settings()
    return create_engine(settings.database_url, pool_pre_ping=True)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Return the process-wide SQLAlchemy session factory."""
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db_session() -> Generator[Session, None, None]:
    """Yield a request-scoped database session."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()
