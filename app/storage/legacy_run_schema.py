"""Immutable Phase 7 schema shared by Core and migration 0002."""

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB

metadata = sa.MetaData()
C = sa.Column
T = sa.Text
Integer = sa.Integer
FK = sa.ForeignKeyConstraint


def table(name, *columns):
    return sa.Table(name, metadata, *columns)


def key(name):
    return C(name, T, primary_key=True)


def scope():
    return C("run_id", T, sa.ForeignKey("runs.id"), primary_key=True)


def body():
    return C("payload", JSONB, nullable=False)


models = table("model_versions", key("id"), body())
graphs = table("graph_versions", key("id"), body())
sources = table("sources", key("id"), body())
runs = table(
    "runs",
    key("id"),
    C("request_key", T, unique=True, nullable=False),
    body(),
    C("status", T, nullable=False),
    C("attempt", Integer, nullable=False, server_default="0"),
    C("lease", T),
    C("expires", sa.DateTime(timezone=True)),
    C("checkpoint", JSONB, nullable=False),
    C("error", T),
    C("model_id", T, sa.ForeignKey("model_versions.id")),
    C("graph_id", T, sa.ForeignKey("graph_versions.id")),
    C("created", sa.DateTime(timezone=True), server_default=sa.func.now()),
    sa.CheckConstraint("status IN ('pending','running','failed','completed')"),
    sa.UniqueConstraint("id", "model_id"),
    sa.Index("runs_by_status", "status", "created"),
)
videos = table(
    "run_videos",
    scope(),
    C("camera", Integer, primary_key=True),
    C("source_id", T, sa.ForeignKey("sources.id"), nullable=False),
    sa.CheckConstraint("camera BETWEEN 0 AND 7"),
    sa.UniqueConstraint("run_id", "source_id"),
)


def video_fk():
    return FK(["run_id", "camera"], ["run_videos.run_id", "run_videos.camera"])


def track_fk(name):
    return FK(["run_id", name], ["tracklets.run_id", "tracklets.key"])


identities = table("identities", scope(), key("id"), body())
tracks = table(
    "tracklets",
    scope(),
    key("key"),
    C("camera", Integer, nullable=False),
    C("start_us", sa.BigInteger),
    C("end_us", sa.BigInteger),
    C("identity", T, nullable=False),
    C("exclusion", T),
    video_fk(),
    FK(["run_id", "identity"], ["identities.run_id", "identities.id"]),
    sa.CheckConstraint("start_us <= end_us"),
    sa.Index("track_identity", "run_id", "identity"),
    sa.Index("track_camera", "run_id", "camera"),
)
observations = table(
    "observations",
    scope(),
    key("track"),
    C("frame", Integer, primary_key=True),
    C("timestamp_us", sa.BigInteger),
    body(),
    track_fk("track"),
    sa.Index("obs_frame", "run_id", "frame"),
)
vectors = table(
    "vectors",
    scope(),
    key("track"),
    C("model_id", T, nullable=False),
    C("embedding", Vector(1280), nullable=False),
    track_fk("track"),
    FK(["run_id", "model_id"], ["runs.id", "runs.model_id"]),
)
decisions = table(
    "decisions",
    scope(),
    key("left_key"),
    key("right_key"),
    body(),
    track_fk("left_key"),
    track_fk("right_key"),
    sa.CheckConstraint('left_key COLLATE "C" < right_key COLLATE "C"'),
    sa.Index("decision_reverse", "run_id", "right_key"),
)
links = table(
    "identity_links",
    scope(),
    key("left_key"),
    key("right_key"),
    C("identity", T, nullable=False),
    FK(
        ["run_id", "left_key", "right_key"],
        ["decisions.run_id", "decisions.left_key", "decisions.right_key"],
    ),
    FK(["run_id", "identity"], ["identities.run_id", "identities.id"]),
    sa.Index("links_identity", "run_id", "identity"),
)
evaluations = table("evaluations", scope(), key("kind"), body())
