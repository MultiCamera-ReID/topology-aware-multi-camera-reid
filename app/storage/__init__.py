"""Persistence boundary.

SQLAlchemy sessions, repositories, migrations, and pgvector access are added in
later database phases. Domain modules should not scatter raw SQL.
"""
