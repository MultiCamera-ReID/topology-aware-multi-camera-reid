"""Check restored current recordings against the read-only external archive."""

import hashlib

from sqlalchemy import text

from app.api.archive_review import SOURCE, source_path
from app.core.archive_media import media_path
from app.storage.database import get_session_factory


def reconcile(db):
    checked = unavailable = 0
    for site in db.scalars(text("SELECT id FROM archive_sites")):
        rows = db.execute(text(SOURCE), {"site": site}).mappings()
        for row in rows:
            if not row["available"]:
                unavailable += 1
                continue
            try:
                path = source_path(row)
                with path.open("rb") as stream:
                    if (
                        hashlib.file_digest(stream, "sha256").hexdigest()
                        != row["fingerprint"]
                    ):
                        raise ValueError("Fingerprint mismatch")
                source_path(row)
            except Exception as exc:
                raise ValueError(
                    f"Reconnect or repair original recording {row['id']}"
                ) from exc
            checked += 1
    evidence = 0
    for row in db.execute(
        text(
            "SELECT site_id,locator,file_bytes FROM archive_media "
            "WHERE expires IS NULL OR expires > now()"
        )
    ).mappings():
        path = media_path(row["locator"], row["site_id"])
        if not path.is_file() or path.stat().st_size != row["file_bytes"]:
            raise ValueError(f"Missing or changed evidence: {row['locator']}")
        evidence += 1
    print(f"Verified {evidence} evidence files")
    print(f"Verified {checked} current recordings. Already unavailable: {unavailable}")


if __name__ == "__main__":
    with get_session_factory()() as session:
        reconcile(session)
