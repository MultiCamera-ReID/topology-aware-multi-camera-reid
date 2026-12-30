"""Additive recording schema. Keep the Phase 7 migration metadata unchanged."""

from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from app.storage import legacy_run_schema as original

metadata = sa.MetaData()
for table in original.metadata.sorted_tables:
    table.to_metadata(metadata)

C = sa.Column
T = sa.Text

local_accounts = sa.Table(
    "local_accounts",
    metadata,
    C("username", T, primary_key=True),
    C("password_hash", T, nullable=False),
    C("role", T, nullable=False),
    C("can_search", sa.Boolean, nullable=False, server_default=sa.false()),
    C("enabled", sa.Boolean, nullable=False, server_default=sa.true()),
    sa.CheckConstraint("role IN ('admin','operator')"),
)
local_sessions = sa.Table(
    "local_sessions",
    metadata,
    C("digest", T, primary_key=True),
    C(
        "username",
        T,
        sa.ForeignKey("local_accounts.username", ondelete="CASCADE"),
        nullable=False,
    ),
    C("expires_at", sa.DateTime(timezone=True), nullable=False),
)
local_access_events = sa.Table(
    "local_access_events",
    metadata,
    C("id", sa.BigInteger, primary_key=True),
    C(
        "occurred_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    C("actor", T, nullable=False),
    C("action", T, nullable=False),
    C("outcome", T, nullable=False),
)

sessions = sa.Table(
    "recording_sessions",
    metadata,
    C("id", T, primary_key=True),
    C("name", T, nullable=False),
    C("revision", sa.Integer, nullable=False),
    C("start", T),
    C("timezone", T),
    C("created", sa.DateTime(timezone=True), server_default=sa.func.now()),
)

revisions = sa.Table(
    "recording_revisions",
    metadata,
    C(
        "session_id",
        T,
        sa.ForeignKey("recording_sessions.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    C("revision", sa.Integer, primary_key=True),
    C("snapshot", JSONB, nullable=False),
)

bindings = sa.Table(
    "recording_runs",
    metadata,
    C("run_id", T, sa.ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True),
    C("session_id", T, nullable=False),
    C("revision", sa.Integer, nullable=False),
    sa.ForeignKeyConstraint(
        ["session_id", "revision"],
        ["recording_revisions.session_id", "recording_revisions.revision"],
    ),
)

media = sa.Table(
    "recording_media",
    metadata,
    C("id", T, primary_key=True),
    C(
        "session_id",
        T,
        sa.ForeignKey("recording_sessions.id", ondelete="CASCADE"),
        nullable=False,
    ),
    C("filename", T, nullable=False, unique=True),
    C("original_name", T, nullable=False),
    C("sha256", T, nullable=False),
    C("bytes", sa.BigInteger, nullable=False),
    C("duration_us", sa.BigInteger, nullable=False),
    C("width", sa.Integer, nullable=False),
    C("height", sa.Integer, nullable=False),
    C("time_base", T, nullable=False),
    C("fps", T, nullable=False),
    sa.UniqueConstraint("session_id", "id"),
)

cameras = sa.Table(
    "recording_cameras",
    metadata,
    C("id", T, primary_key=True),
    C(
        "session_id",
        T,
        sa.ForeignKey("recording_sessions.id", ondelete="CASCADE"),
        nullable=False,
    ),
    C("camera", sa.Integer, nullable=False),
    C("name", T, nullable=False),
    C("offset_us", sa.BigInteger, nullable=False),
    C("media_id", T, unique=True),
    sa.CheckConstraint("camera BETWEEN 0 AND 7"),
    sa.UniqueConstraint("session_id", "camera"),
    sa.ForeignKeyConstraint(
        ["session_id", "media_id"], ["recording_media.session_id", "recording_media.id"]
    ),
)
tables = [sessions, revisions, bindings, media, cameras]


def bind_run(db, rid, payload):
    """Keep a re-encoding in its original recording revision."""
    parent = payload.get("parent_id")
    prior = (
        db.execute(sa.select(bindings).where(bindings.c.run_id == parent)).first()
        if parent
        else None
    )
    if prior:
        sid, version = prior.session_id, prior.revision
    else:
        sid, version = str(uuid4()), 1
        name = ("Video" if payload["mode"] == "video" else "SCOUT") + " · " + rid[:8]
        db.execute(sessions.insert().values(id=sid, name=name, revision=version))
        sources = [
            dict(
                id=str(uuid4()),
                session_id=sid,
                camera=s["camera"],
                name=s.get("file") or f"Camera {s['camera']:02d}",
                offset_us=s.get("offset_us", 0),
            )
            for s in payload["sources"]
        ]
        db.execute(cameras.insert(), sources)
        db.execute(
            revisions.insert().values(
                session_id=sid,
                revision=version,
                snapshot=dict(name=name, cameras=sources),
            )
        )
    db.execute(bindings.insert().values(run_id=rid, session_id=sid, revision=version))
