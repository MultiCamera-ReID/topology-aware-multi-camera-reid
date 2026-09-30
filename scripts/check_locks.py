import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import create_engine, text
from app.core.config import load_settings

settings = load_settings()
engine = create_engine(settings.database_url)

with engine.connect() as conn:
    # Terminate ALL other sessions (force unlock everything)
    result = conn.execute(text(
        "SELECT pg_terminate_backend(pid) "
        "FROM pg_stat_activity "
        "WHERE datname = current_database() "
        "AND pid <> pg_backend_pid()"
    ))
    terminated = result.fetchall()
    print(f"Terminated {len(terminated)} session(s).")
    conn.commit()
