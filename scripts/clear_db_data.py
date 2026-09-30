"""Clear all pipeline data (not schema) then re-register sources."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.storage.database import get_session_factory
from app.storage.models import (
    CrossCameraMatch, GlobalIdentity, IdentityLink,
    Embedding, Observation, Tracklet,
    ProcessingSession, Video, Camera
)

db = get_session_factory()()
try:
    print("Deleting in dependency order...")
    for model in [CrossCameraMatch, IdentityLink, GlobalIdentity, Embedding, Observation, Tracklet, ProcessingSession, Video, Camera]:
        count = db.query(model).delete()
        print(f"  Deleted {count} rows from {model.__tablename__}")
    db.commit()
    print("Done. DB is clean.")
except Exception as e:
    db.rollback()
    print(f"Error: {e}")
finally:
    db.close()
