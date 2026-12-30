"""Versioned, site-scoped camera topology configuration."""

import json
from datetime import UTC
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
    StringConstraints,
    model_validator,
)
from sqlalchemy import text

from app.api.registry import require_site
from app.api.runs import SessionDep
from app.storage.map_search import pinned_map, search_preference

router = APIRouter(prefix="/v2/sites/{site}/topology", tags=["Site topology"])
Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
TravelBounds = tuple[FiniteFloat, FiniteFloat, FiniteFloat]


class Edge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_camera_id: UUID
    target_camera_id: UUID
    relationship: Literal["transition", "overlap"]
    travel_seconds: TravelBounds | None = None
    distance_m: FiniteFloat | None = Field(default=None, gt=0, le=100_000)
    uncertainty: Literal["low", "medium", "high"] = "high"
    provenance: Label = "manual"
    notes: str | None = Field(default=None, max_length=1000)
    effective_from: AwareDatetime | None = None
    effective_to: AwareDatetime | None = None

    @model_validator(mode="after")
    def validate_edge(self):
        if self.source_camera_id == self.target_camera_id:
            raise ValueError("A camera cannot connect to itself")
        if self.relationship == "overlap" and str(self.source_camera_id) > str(
            self.target_camera_id
        ):
            raise ValueError("For overlap, list the lexically smaller camera ID first")
        if self.travel_seconds is not None:
            low, typical, high = self.travel_seconds
            if low < 0 or not low <= typical <= high or high > 86_400:
                raise ValueError("Travel seconds must be ordered within one day")
        if self.relationship == "overlap" and self.travel_seconds is not None:
            raise ValueError(
                "Overlapping views use simultaneous timing, not travel bounds"
            )
        if (
            self.effective_from
            and self.effective_to
            and self.effective_from.astimezone(UTC) >= self.effective_to.astimezone(UTC)
        ):
            raise ValueError("Topology effective end must follow its start")
        return self


class Position(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: FiniteFloat = Field(ge=0, le=1440)
    y: FiniteFloat = Field(ge=0, le=970)


class Publish(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=0)
    edges: list[Edge] = Field(max_length=5000)
    layout: dict[UUID, Position] | None = Field(default=None, max_length=2000)


class SaveDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=0)
    base_revision: int = Field(ge=0)
    edges: list[Edge] = Field(max_length=5000)
    layout: dict[UUID, Position] = Field(max_length=2000)


class SetSearchMap(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int | None = Field(gt=0)
    expected_version: int = Field(ge=0)


def public_search_preference(preference):
    return {
        "revision": preference["revision"] if preference else None,
        "version": preference["version"] if preference else 0,
        "available": not preference or preference["revision"] is None
        or preference["edges"] is not None,
    }


@router.get("/search")
def get_search_map(site: UUID, db: SessionDep):
    require_site(db, site)
    return public_search_preference(search_preference(db, site))


@router.put("/search")
def set_search_map(site: UUID, body: SetSearchMap, db: SessionDep):
    require_site(db, site, lock=True)
    preference = public_search_preference(search_preference(db, site))
    if preference["version"] != body.expected_version:
        raise HTTPException(409, "The search map setting changed. Reload the setting and try again.")
    if body.revision == preference["revision"]:
        return preference
    pinned_map(db, site, body.revision)
    db.execute(
        text("""INSERT INTO archive_map_search(site_id,revision,version)
                VALUES (:site,:revision,1)
                ON CONFLICT (site_id) DO UPDATE
                SET revision=EXCLUDED.revision,version=archive_map_search.version+1"""),
        {"site": site, "revision": body.revision},
    )
    updated = public_search_preference(search_preference(db, site))
    db.commit()
    return updated


def draft_row(db, site):
    row = db.execute(
        text("""SELECT version,base_revision,edges,layout,updated_at
                FROM archive_topology_drafts WHERE site_id=:site"""),
        {"site": site},
    ).mappings().one_or_none()
    return dict(row) if row is not None else None


def current(db, site):
    return (
        db.execute(
            text("""SELECT revision,edges,created_at,layout
            FROM archive_topology_revisions
            WHERE site_id=:site ORDER BY revision DESC LIMIT 1"""),
            {"site": site},
        )
        .mappings()
        .one_or_none()
    )


def validate_site_edges(db, site, edges, layout=None):
    cameras = set(
        db.scalars(
            text("SELECT id FROM archive_cameras WHERE site_id=:site"), {"site": site}
        )
    )
    unknown = sorted(
        {
            str(camera)
            for edge in edges
            for camera in (edge.source_camera_id, edge.target_camera_id)
            if camera not in cameras
        }
    )
    if set(layout or ()) - cameras:
        raise HTTPException(422, "Layout references cameras outside this site")
    if unknown:
        raise HTTPException(
            422, f"Topology references cameras outside this site: {', '.join(unknown)}"
        )
    groups = {}
    for edge in edges:
        key = (edge.relationship, edge.source_camera_id, edge.target_camera_id)
        start = edge.effective_from.astimezone(UTC) if edge.effective_from else None
        end = edge.effective_to.astimezone(UTC) if edge.effective_to else None
        for old_start, old_end in groups.setdefault(key, []):
            if (end is None or old_start is None or old_start < end) and (
                old_end is None or start is None or start < old_end
            ):
                raise HTTPException(
                    422,
                    "Duplicate or overlapping effective periods for the same camera "
                    "relationship",
                )
        groups[key].append((start, end))
    return sorted(
        cameras
        - {
            camera
            for edge in edges
            for camera in (edge.source_camera_id, edge.target_camera_id)
        },
        key=str,
    )


def report(edges, unconnected):
    warnings = []
    for camera in unconnected:
        warnings.append(
            {
                "code": "camera_without_links",
                "camera_id": str(camera),
                "message": "No topology relationship is configured for this camera.",
            }
        )
    for edge in edges:
        relationship = (
            edge.get("relationship") if isinstance(edge, dict) else edge.relationship
        )
        uncertainty = (
            edge.get("uncertainty") if isinstance(edge, dict) else edge.uncertainty
        )
        source = (
            edge.get("source_camera_id")
            if isinstance(edge, dict)
            else edge.source_camera_id
        )
        target = (
            edge.get("target_camera_id")
            if isinstance(edge, dict)
            else edge.target_camera_id
        )
        if relationship == "transition" and uncertainty == "high":
            warnings.append(
                {
                    "code": "high_uncertainty",
                    "source_camera_id": str(source),
                    "target_camera_id": str(target),
                    "message": "This transition is provisional and should be verified.",
                }
            )
    return {
        "valid": True,
        "unconnected_camera_ids": [str(camera) for camera in unconnected],
        "warnings": warnings,
    }


@router.get("")
def get_topology(site: UUID, db: SessionDep):
    if (
        db.scalar(text("SELECT id FROM archive_sites WHERE id=:site"), {"site": site})
        is None
    ):
        raise HTTPException(404, "Unknown site")
    row = current(db, site)
    edges = row["edges"] if row else []
    cameras = (
        db.execute(
            text(
                "SELECT id,name FROM archive_cameras WHERE site_id=:site "
                "ORDER BY name,id"
            ),
            {"site": site},
        )
        .mappings()
        .all()
    )
    connected = {edge["source_camera_id"] for edge in edges} | {
        edge["target_camera_id"] for edge in edges
    }
    unconnected = [
        camera["id"] for camera in cameras if str(camera["id"]) not in connected
    ]
    return {
        "revision": row["revision"] if row else 0,
        "created_at": row["created_at"] if row else None,
        "cameras": [dict(camera) for camera in cameras],
        "edges": edges,
        "layout": row["layout"] if row else {},
        "validation": report(edges, unconnected),
    }


@router.get("/history")
def topology_history(site: UUID, db: SessionDep):
    if (
        db.scalar(text("SELECT id FROM archive_sites WHERE id=:site"), {"site": site})
        is None
    ):
        raise HTTPException(404, "Unknown site")
    return (
        db.execute(
            text(
                """WITH recent AS (
                    SELECT revision,created_at,edges FROM archive_topology_revisions
                    WHERE site_id=:site ORDER BY revision DESC LIMIT 100
                ), active AS (
                    SELECT r.revision,r.created_at,r.edges FROM archive_topology_revisions r
                    JOIN archive_map_search pref ON pref.site_id=r.site_id AND pref.revision=r.revision
                    WHERE r.site_id=:site AND NOT EXISTS (
                        SELECT 1 FROM recent WHERE recent.revision=r.revision
                    )
                )
                SELECT revision,created_at,jsonb_array_length(edges) AS edge_count FROM recent
                UNION ALL
                SELECT revision,created_at,jsonb_array_length(edges) AS edge_count FROM active
                ORDER BY revision DESC"""
            ),
            {"site": site},
        )
        .mappings()
        .all()
    )


@router.get("/revisions/{revision}")
def topology_revision(site: UUID, revision: int, db: SessionDep):
    row = (
        db.execute(
            text("""SELECT revision,created_at,edges,layout
                FROM archive_topology_revisions
                WHERE site_id=:site AND revision=:revision"""),
            {"site": site, "revision": revision},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Unknown topology revision")
    return dict(row)


@router.post("/validate")
def validate_topology(site: UUID, body: Publish, db: SessionDep):
    require_site(db, site)
    previous = current(db, site)
    revision = previous["revision"] if previous else 0
    if revision != body.expected_revision:
        raise HTTPException(409, f"Map changed. Current revision is {revision}.")
    unconnected = validate_site_edges(db, site, body.edges, body.layout)
    return report(body.edges, unconnected)


@router.get("/draft")
def get_draft(site: UUID, db: SessionDep):
    require_site(db, site)
    return draft_row(db, site)


@router.put("/draft")
def save_draft(site: UUID, body: SaveDraft, db: SessionDep):
    require_site(db, site, lock=True)
    saved = draft_row(db, site)
    if body.expected_version != (saved["version"] if saved else 0):
        raise HTTPException(
            409, "Someone saved a newer draft. Load the saved draft before replacing it."
        )
    if body.base_revision and not db.scalar(
        text("""SELECT revision FROM archive_topology_revisions
                WHERE site_id=:site AND revision=:base"""),
        {"site": site, "base": body.base_revision},
    ):
        raise HTTPException(422, "That published revision does not exist at this site.")
    validate_site_edges(db, site, body.edges, body.layout)
    content = body.model_dump(mode="json")
    row = db.execute(
        text("""INSERT INTO archive_topology_drafts(site_id,version,base_revision,edges,layout)
                VALUES (:site,1,:base,CAST(:edges AS jsonb),CAST(:layout AS jsonb))
                ON CONFLICT (site_id) DO UPDATE SET
                    version=archive_topology_drafts.version+1,
                    base_revision=EXCLUDED.base_revision,edges=EXCLUDED.edges,
                    layout=EXCLUDED.layout,updated_at=clock_timestamp()
                RETURNING version,base_revision,edges,layout,updated_at"""),
        {"site": site, "base": body.base_revision,
         "edges": json.dumps(content["edges"]), "layout": json.dumps(content["layout"])},
    ).mappings().one()
    db.commit()
    return dict(row)


@router.post("")
def publish_topology(site: UUID, body: Publish, db: SessionDep):
    require_site(db, site, lock=True)
    previous = current(db, site)
    revision = previous["revision"] if previous else 0
    if revision != body.expected_revision:
        raise HTTPException(
            409, f"Topology changed since it was loaded; current revision is {revision}"
        )
    unconnected = validate_site_edges(db, site, body.edges, body.layout)
    layout = (
        {str(key): value.model_dump(mode="json") for key, value in body.layout.items()}
        if body.layout is not None
        else previous["layout"]
        if previous
        else {}
    )
    next_revision = revision + 1
    edges = [edge.model_dump(mode="json") for edge in body.edges]
    params = {"site": site, "revision": next_revision, "base": revision,
              "layout": json.dumps(layout), "edges": json.dumps(edges)}
    db.execute(
        text("""INSERT INTO archive_topology_revisions(site_id,revision,edges,layout)
        VALUES (:site,:revision,CAST(:edges AS jsonb),CAST(:layout AS jsonb))"""),
        params,
    )
    db.execute(
        text("""UPDATE archive_topology_drafts SET base_revision=:revision,version=version+1
                WHERE site_id=:site AND base_revision=:base
                  AND edges=CAST(:edges AS jsonb) AND layout=CAST(:layout AS jsonb)"""),
        params,
    )
    db.commit()
    return {
        "revision": next_revision,
        "layout": layout,
        "edges": edges,
        "validation": report(body.edges, unconnected),
    }
