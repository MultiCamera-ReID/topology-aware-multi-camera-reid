"""Exercise the SQL-only migration contract without committing schema changes."""

import os

import pytest
from app.storage.database import get_engine
from app.storage.migration_checks import migration_checks
from app.storage.recordings import metadata

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("RUN_DB_INTEGRATION") != "1", reason="Disposable PostgreSQL required"
    ),
]


def test_sql_only_contract_detects_changed_column():
    with get_engine().connect() as connection:
        include, validate = migration_checks(connection, metadata)
        assert include(None, "unknown_table", "table", True, None)
        assert include(None, "local_accounts", "table", True, None)
        assert not include(None, "archive_sites", "table", True, None)
        validate(None, None, None)
        connection.exec_driver_sql(
            "ALTER TABLE archive_sites ADD COLUMN phase7_probe integer"
        )
        with pytest.raises(ValueError, match="phase7_probe"):
            validate(None, None, None)
        connection.rollback()
        validate(None, None, None)
