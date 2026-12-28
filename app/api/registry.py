"""Site and camera administration for the local V2 archive."""

import json
import os
from datetime import UTC
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Response
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.api.runs import SessionDep
from app.storage.archive import activate_revision, register_segments

router = APIRouter(prefix="/v2/sites", tags=["Camera registry"])
Label = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\x00-\x1f]+$"
    ),
]


class Name(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Label


SiteKind = Literal["standard", "demo", "qa"]


def test_sites_allowed() -> bool:
    """Only an explicit server setting unlocks demo/QA sites before M16 accounts."""
    return os.getenv("ARCHIVE_ALLOW_TEST_SITES", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def require_test_site_access(kind: str) -> None:
    if kind != "standard" and not test_sites_allowed():
        raise HTTPException(
            403,
            "This site is classified as a test or demo site and is unavailable in operator mode.",
        )


class Site(Name):
    timezone: Label
    site_kind: SiteKind = "standard"


class SiteEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Label | None = None
    timezone: Label | None = None
    site_kind: SiteKind | None = None


class Location(Name):
    parent_id: UUID | None = None


class Camera(Name):
    location_id: UUID | None = None


class CameraLocation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_id: UUID | None = None
    new_location_name: Label | None = None

    @model_validator(mode="after")
    def one_location(self):
        if self.location_id and self.new_location_name:
            raise ValueError("Choose an existing location or create a new one")
        return self


class BulkCameraLocation(CameraLocation):
    camera_ids: list[UUID] = Field(min_length=1, max_length=500)


class Binding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: UUID
    channel: Label
    starts_at: AwareDatetime
    ends_at: AwareDatetime | None = None


class Recording(BaseModel):
    model_config = ConfigDict(extra="forbid")
    binding_id: UUID
    external_key: Label
    fingerprint: Annotated[str, StringConstraints(pattern="^[a-f0-9]{64}$")]
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    clock_revision: Label


class EndAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ends_at: AwareDatetime


class SourceEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    adapter: Label | None = None
    secret_ref: Label | None = None
    settings: dict | None = None


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")
    adapter: Label = "manual"
    secret_ref: Label | None = None
    settings: dict = Field(default_factory=dict)


def clean_settings(value):
    if isinstance(value, dict):
        return {
            key: clean_settings(item)
            for key, item in value.items()
            if not any(word in key.lower() for word in ("password", "secret", "token"))
        }
    if isinstance(value, list):
        return [clean_settings(item) for item in value]
    return value


def validate_source_settings(adapter, settings):
    if adapter != "local-folder":
        return
    if not isinstance(settings, dict):
        raise HTTPException(422, "Local-folder settings must be an object")
    root = settings.get("root")
    paths = settings.get("channel_paths")
    if not isinstance(root, str) or not Path(root).is_absolute():
        raise HTTPException(422, "Local-folder root must be an absolute server path")
    if not isinstance(paths, dict) or not paths:
        raise HTTPException(422, "Configure at least one channel folder")
    allowed = Path(os.getenv("ARCHIVE_ROOT", "/archive")).resolve(strict=False)
    try:
        Path(root).resolve(strict=False).relative_to(allowed)
    except ValueError as error:
        raise HTTPException(
            422, "Local-folder root must be inside the archive mount"
        ) from error
    for channel, relative in paths.items():
        if (
            not isinstance(channel, str)
            or not channel.strip()
            or not isinstance(relative, str)
            or not relative.strip()
            or Path(relative).is_absolute()
            or ".." in Path(relative).parts
        ):
            raise HTTPException(422, "Use channel names and relative channel folders")


@router.put("/{site}")
def edit_site(site: UUID, body: SiteEdit, db: SessionDep):
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "Provide a site field")
    if "timezone" in changes:
        try:
            ZoneInfo(changes["timezone"])
        except (ValueError, ZoneInfoNotFoundError) as error:
            raise HTTPException(422, "Choose an IANA time zone") from error
    if "site_kind" in changes:
        require_test_site_access(changes["site_kind"])
    require_site(db, site, lock=True)
    return save(
        db,
        """UPDATE archive_sites SET name=coalesce(:name,name),
        timezone=coalesce(:timezone,timezone),
        site_kind=coalesce(:site_kind,site_kind) WHERE id=:site RETURNING *""",
        dict(
            site=site,
            name=changes.get("name"),
            timezone=changes.get("timezone"),
            site_kind=changes.get("site_kind"),
        ),
    )


def require_site(db, site, *, lock=False):
    sql = "SELECT id, site_kind FROM archive_sites WHERE id=:site"
    if lock:
        sql += " FOR UPDATE"
    row = db.execute(text(sql), {"site": site}).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Unknown site")
    require_test_site_access(row["site_kind"])


def save(db, statement, params):
    try:
        row = db.execute(text(statement), params).mappings().one_or_none()
        if row is None:
            raise HTTPException(404, "Unknown registry entry")
        db.commit()
        return dict(row)
    except IntegrityError as error:
        db.rollback()
        if error.orig.sqlstate == "23P01":
            raise HTTPException(
                409, "Channel already assigned during this interval"
            ) from error
        raise HTTPException(422, "Invalid site or registry reference") from error


@router.get("")
def sites(db: SessionDep, response: Response):
    allow_test = test_sites_allowed()
    response.headers["X-Site-Access-Mode"] = "admin" if allow_test else "operator"
    where = "" if allow_test else "WHERE site.site_kind = 'standard'"
    return (
        db.execute(
            text(
                f"""SELECT site.id,site.name,site.timezone,site.site_kind,
                EXISTS (
                    SELECT 1 FROM archive_recording_revisions revision
                    JOIN archive_revision_status status
                      ON status.site_id=revision.site_id
                     AND status.revision_id=revision.id
                    WHERE revision.site_id=site.id AND status.current_revision
                      AND status.available
                ) AS has_archive
                FROM archive_sites site
                {where}
                ORDER BY has_archive DESC,site.name,site.id"""
            )
        )
        .mappings()
        .all()
    )


@router.post("", status_code=201)
def create_site(body: Site, db: SessionDep):
    require_test_site_access(body.site_kind)
    try:
        ZoneInfo(body.timezone)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise HTTPException(422, "Choose an IANA time zone") from error
    try:
        row = (
            db.execute(
                text(
                    "INSERT INTO archive_sites(name,timezone,site_kind) "
                    "VALUES (:name,:timezone,:site_kind) RETURNING *"
                ),
                body.model_dump(),
            )
            .mappings()
            .one()
        )
        db.execute(
            text("INSERT INTO archive_cache_policies(site_id) VALUES (:site)"),
            {"site": row["id"]},
        )
        db.commit()
        return dict(row)
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(422, "Invalid site or registry reference") from error


@router.get("/{site}")
def registry(site: UUID, db: SessionDep):
    require_site(db, site)
    queries = {
        "locations": """SELECT * FROM archive_locations
                        WHERE site_id=:site ORDER BY name,id""",
        "cameras": "SELECT * FROM archive_cameras WHERE site_id=:site ORDER BY name,id",
        "sources": """SELECT id,adapter,secret_ref,settings FROM archive_sources
                      WHERE site_id=:site ORDER BY id""",
        "bindings": """SELECT id,source_id,camera_id,channel,lower(active) AS starts_at,
                        upper(active) AS ends_at FROM archive_channel_bindings
                        WHERE site_id=:site ORDER BY channel,lower(active)""",
    }
    return {
        key: [
            {
                **{key: value for key, value in row.items() if key != "secret_ref"},
                **(
                    {
                        "settings": clean_settings(row["settings"]),
                        "secret_configured": row["secret_ref"] is not None,
                    }
                    if key == "sources"
                    else {}
                ),
            }
            for row in db.execute(text(sql), dict(site=site)).mappings().all()
        ]
        for key, sql in queries.items()
    }


@router.post("/{site}/locations", status_code=201)
def add_location(site: UUID, body: Location, db: SessionDep):
    require_site(db, site, lock=True)
    return save(
        db,
        """INSERT INTO archive_locations(site_id,name,parent_id)
        VALUES (:site,:name,:parent_id) RETURNING *""",
        dict(site=site, **body.model_dump()),
    )


@router.post("/{site}/cameras", status_code=201)
def add_camera(site: UUID, body: Camera, db: SessionDep):
    require_site(db, site, lock=True)
    return save(
        db,
        """INSERT INTO archive_cameras(site_id,name,location_id)
        VALUES (:site,:name,:location_id) RETURNING *""",
        dict(site=site, **body.model_dump()),
    )


@router.put("/{site}/cameras/{camera}")
def edit_camera(site: UUID, camera: UUID, body: Camera, db: SessionDep):
    require_site(db, site, lock=True)
    return save(
        db,
        """UPDATE archive_cameras SET name=:name,location_id=:location_id
        WHERE site_id=:site AND id=:camera RETURNING *""",
        dict(site=site, camera=camera, **body.model_dump()),
    )


def resolve_camera_location(site, body, db):
    location = None
    if body.new_location_name:
        location = (
            db.execute(
                text("""
            INSERT INTO archive_locations(site_id,name) VALUES(:site,:name)
            RETURNING id,name,parent_id
        """),
                {"site": site, "name": body.new_location_name},
            )
            .mappings()
            .one()
        )
    elif body.location_id:
        location = (
            db.execute(
                text("""
            SELECT id,name,parent_id FROM archive_locations
            WHERE site_id=:site AND id=:id
        """),
                {"site": site, "id": body.location_id},
            )
            .mappings()
            .one_or_none()
        )
        if location is None:
            raise HTTPException(422, "Choose a location from this site")
    return location


@router.put("/{site}/cameras/bulk/location")
def assign_camera_locations(site: UUID, body: BulkCameraLocation, db: SessionDep):
    require_site(db, site, lock=True)
    cameras = list(dict.fromkeys(body.camera_ids))
    params = {"site": site, "cameras": cameras}
    scope = "site_id=:site AND id=ANY(CAST(:cameras AS uuid[]))"
    found = db.scalar(text(f"SELECT count(*) FROM archive_cameras WHERE {scope}"), params)
    if found != len(cameras):
        raise HTTPException(404, "Choose cameras from this site")
    location = resolve_camera_location(site, body, db)
    db.execute(
        text(f"UPDATE archive_cameras SET location_id=:location WHERE {scope}"),
        {**params, "location": location["id"] if location else None},
    )
    db.commit()
    return {"updated": found, "location": dict(location) if location else None}


@router.put("/{site}/cameras/{camera}/location")
def assign_camera_location(
    site: UUID, camera: UUID, body: CameraLocation, db: SessionDep
):
    require_site(db, site, lock=True)
    params = {"site": site, "camera": camera}
    if db.scalar(
        text("SELECT id FROM archive_cameras WHERE site_id=:site AND id=:camera"), params
    ) is None:
        raise HTTPException(404, "Unknown camera")

    location = resolve_camera_location(site, body, db)
    updated = save(
        db,
        """UPDATE archive_cameras SET location_id=:location
        WHERE site_id=:site AND id=:camera RETURNING location_id""",
        {**params, "location": location["id"] if location else None},
    )
    return {**updated, "location": dict(location) if location else None}


@router.put("/{site}/sources/{source}")
def edit_source(site: UUID, source: UUID, body: SourceEdit, db: SessionDep):
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "Provide a source field")
    require_site(db, site, lock=True)
    current = (
        db.execute(
            text(
                "SELECT adapter,settings FROM archive_sources "
                "WHERE site_id=:site AND id=:source"
            ),
            {"site": site, "source": source},
        )
        .mappings()
        .one_or_none()
    )
    if current is None:
        raise HTTPException(404, "Unknown registry entry")
    validate_source_settings(
        changes.get("adapter") or current["adapter"],
        changes.get("settings")
        if changes.get("settings") is not None
        else current["settings"],
    )
    result = save(
        db,
        """UPDATE archive_sources SET adapter=coalesce(:adapter,adapter),
        secret_ref=CASE WHEN :secret_set THEN :secret_ref ELSE secret_ref END,
        settings=coalesce(CAST(:settings AS jsonb),settings)
        WHERE site_id=:site AND id=:source RETURNING id,adapter,secret_ref,settings""",
        dict(
            site=site,
            source=source,
            adapter=changes.get("adapter"),
            secret_ref=changes.get("secret_ref"),
            secret_set="secret_ref" in changes,
            settings=json.dumps(changes["settings"]) if "settings" in changes else None,
        ),
    )
    return {
        "id": result["id"],
        "adapter": result["adapter"],
        "settings": clean_settings(result["settings"]),
        "secret_configured": result["secret_ref"] is not None,
    }


@router.post("/{site}/sources", status_code=201)
def manual_source(site: UUID, db: SessionDep, body: Source | None = None):
    body = body or Source()
    validate_source_settings(body.adapter, body.settings)
    require_site(db, site, lock=True)
    result = save(
        db,
        """INSERT INTO archive_sources(site_id,adapter,secret_ref,settings)
        VALUES (:site,:adapter,:secret_ref,CAST(:settings AS jsonb))
        RETURNING id,adapter,secret_ref,settings""",
        dict(
            site=site,
            adapter=body.adapter,
            secret_ref=body.secret_ref,
            settings=json.dumps(body.settings),
        ),
    )
    return {
        "id": result["id"],
        "adapter": result["adapter"],
        "settings": clean_settings(result["settings"]),
        "secret_configured": result["secret_ref"] is not None,
    }


@router.post("/{site}/cameras/{camera}/bindings", status_code=201)
def assign(site: UUID, camera: UUID, body: Binding, db: SessionDep):
    require_site(db, site, lock=True)
    if body.ends_at and body.ends_at.astimezone(UTC) <= body.starts_at.astimezone(UTC):
        raise HTTPException(422, "End must follow start")
    return save(
        db,
        """INSERT INTO archive_channel_bindings
        (site_id,source_id,channel,camera_id,active)
        VALUES (:site,:source_id,:channel,:camera,tstzrange(:starts_at,:ends_at,'[)'))
        RETURNING id,camera_id,channel,source_id,lower(active) AS starts_at,
                  upper(active) AS ends_at""",
        dict(site=site, camera=camera, **body.model_dump()),
    )


@router.put("/{site}/locations/{location}")
def rename_location(site: UUID, location: UUID, body: Location, db: SessionDep):
    require_site(db, site, lock=True)
    row = db.execute(
        text(
            "SELECT parent_id FROM archive_locations "
            "WHERE site_id=:site AND id=:location"
        ),
        dict(site=site, location=location),
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Unknown registry entry")
    if body.parent_id == location:
        raise HTTPException(422, "Location cannot parent itself")
    if body.parent_id is not None:
        valid_parent = db.scalar(
            text(
                """
                WITH RECURSIVE descendants(id) AS (
                    SELECT id FROM archive_locations
                    WHERE site_id=:site AND id=:location
                    UNION ALL
                    SELECT child.id FROM archive_locations child
                    JOIN descendants parent ON child.parent_id=parent.id
                    WHERE child.site_id=:site
                )
                SELECT true FROM archive_locations WHERE site_id=:site
                AND id=:parent AND id NOT IN (SELECT id FROM descendants)
            """
            ),
            dict(site=site, location=location, parent=body.parent_id),
        )
        if not valid_parent:
            raise HTTPException(422, "Choose a location outside this subtree")
    return save(
        db,
        """UPDATE archive_locations SET name=:name,parent_id=:parent
        WHERE site_id=:site AND id=:location RETURNING *""",
        dict(site=site, location=location, name=body.name, parent=body.parent_id),
    )


@router.put("/{site}/bindings/{binding}/end")
def end_assignment(site: UUID, binding: UUID, body: EndAssignment, db: SessionDep):
    require_site(db, site, lock=True)
    params = dict(site=site, binding=binding, end=body.ends_at)
    if not db.scalar(
        text(
            """
        SELECT true FROM archive_channel_bindings b
        WHERE b.site_id=:site AND b.id=:binding AND lower(active)<:end
          AND (upper_inf(active) OR upper(active)=:end)
          AND NOT EXISTS (
              SELECT 1 FROM archive_recording_revisions r
              WHERE r.binding_id=b.id AND (r.ends_at IS NULL OR r.ends_at>:end))
    """
        ),
        params,
    ):
        raise HTTPException(409, "Check assignment dates and existing recordings")
    return save(
        db,
        """UPDATE archive_channel_bindings
        SET active=tstzrange(lower(active),:end,'[)')
        WHERE site_id=:site AND id=:binding RETURNING id,upper(active) AS ends_at""",
        params,
    )


@router.post("/{site}/recordings")
def register_recording(site: UUID, body: Recording, db: SessionDep):
    """Register a confirmed external reference without uploading or indexing video."""
    require_site(db, site, lock=True)
    params = dict(site=site, **body.model_dump())
    if body.starts_at.astimezone(UTC) >= body.ends_at.astimezone(UTC):
        raise HTTPException(422, "Invalid recording interval")
    source = db.scalar(
        text(
            """
        SELECT source_id FROM archive_channel_bindings
        WHERE id=:binding_id AND site_id=:site
        AND active @> tstzrange(:starts_at,:ends_at,'[)')
    """
        ),
        params,
    )
    if source is None:
        raise HTTPException(422, "Recording outside assignment")
    params["source"] = source
    db.execute(
        text(
            """
        INSERT INTO archive_recordings(site_id,source_id,external_key)
        VALUES (:site,:source,:external_key) ON CONFLICT DO NOTHING
    """
        ),
        params,
    )
    params["recording"] = db.scalar(
        text(
            """
        SELECT id FROM archive_recordings WHERE site_id=:site
        AND source_id=:source AND external_key=:external_key
    """
        ),
        params,
    )
    revision = db.scalar(
        text(
            """
        INSERT INTO archive_recording_revisions(site_id,recording_id,source_id,
            binding_id,fingerprint,time_base_num,time_base_den,clock_revision,
            starts_at,ends_at)
        VALUES (:site,:recording,:source,:binding_id,:fingerprint,1,1000000,
            :clock_revision,:starts_at,:ends_at) ON CONFLICT DO NOTHING RETURNING id
    """
        ),
        params,
    )
    if revision is None:
        revision = db.scalar(
            text(
                """
            SELECT r.id FROM archive_recording_revisions r
            JOIN archive_revision_status s ON s.revision_id=r.id
            WHERE r.recording_id=:recording AND r.binding_id=:binding_id
            AND r.fingerprint=:fingerprint AND r.clock_revision=:clock_revision
            AND r.starts_at=:starts_at AND r.ends_at=:ends_at AND s.current_revision
        """
            ),
            params,
        )
        if revision is None:
            raise HTTPException(409, "Stale revision or inconsistent clock")
    else:
        activate_revision(db, site, revision)
        register_segments(db, site, revision)
    db.commit()
    return {"recording_id": params["recording"], "revision_id": revision}
