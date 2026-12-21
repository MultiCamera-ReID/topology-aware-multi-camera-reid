"""Optional PostgreSQL integration boundary."""

import os

import pytest

pytestmark = pytest.mark.integration


@pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION") != "1",
    reason="Set RUN_DB_INTEGRATION=1 to enable PostgreSQL integration tests",
)
def test_database_connection() -> None:
    sqlalchemy = pytest.importorskip("sqlalchemy")
    from app.core.config import load_settings

    engine = sqlalchemy.create_engine(load_settings().database_url)
    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT 1").scalar_one() == 1
        assert connection.exec_driver_sql(
            "SELECT '[1,0]'::vector <=> '[0,1]'::vector"
        ).scalar_one() == 1.0
