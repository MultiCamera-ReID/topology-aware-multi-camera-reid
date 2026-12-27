"""Local worker contact and evidence-volume capacity for the operator UI."""

import os
from datetime import UTC, datetime, timedelta
from shutil import disk_usage
from threading import Lock

from app.core.archive_media import media_root

CONTACT_WINDOW = timedelta(minutes=2)
_contacts = {}
_lock = Lock()


def note_contact(worker_id):
    now = datetime.now(UTC)
    with _lock:
        _contacts[worker_id] = now
        for worker, seen in list(_contacts.items()):
            if now - seen > CONTACT_WINDOW:
                del _contacts[worker]


def worker_health():
    now = datetime.now(UTC)
    with _lock:
        count = sum(now - seen <= CONTACT_WINDOW for seen in _contacts.values())
        last_seen = max(_contacts.values(), default=None)
    return {"recent_workers": count, "last_seen": last_seen}


def media_volume():
    reserve = max(0, int(os.getenv("ARCHIVE_INDEX_RESERVE_BYTES", str(1024**3))))
    path = media_root()
    try:
        while not path.exists() and path != path.parent:
            path = path.parent
        disk = disk_usage(path)
    except OSError:
        return {
            "free_bytes": None,
            "total_bytes": None,
            "reserve_bytes": reserve,
            "paused": False,
        }
    return {
        "free_bytes": disk.free,
        "total_bytes": disk.total,
        "reserve_bytes": reserve,
        "paused": disk.free < reserve,
    }
