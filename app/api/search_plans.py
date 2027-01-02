"""Interpret and review V2 archive search requests without starting workers."""

import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import yaml
from fastapi import APIRouter, HTTPException, Request
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    NaiveDatetime,
    StringConstraints,
    model_validator,
)
from sqlalchemy import text

from app.api.on_demand import PlanRequest, make_indexed_plan
from app.api.registry import require_site
from app.api.runs import SessionDep
from app.api.search_photos import photo_revision
from app.search.archive_ranking import ranking_info
from app.search.clothing_color import upper_color
from app.search.garments import simple_garment
from app.search.prompts import _local_time, interpret
from app.search.refinement import followup_mode, merge_followup
from app.storage.database import get_settings
from app.storage.map_search import require_available, search_preference
from app.storage.scheduler import inspect_scope

router = APIRouter(prefix="/v2/sites/{site}/search-plans", tags=["Prompt planning"])
Prompt = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]


class LocalWindow(BaseModel):
    start: NaiveDatetime
    end: NaiveDatetime
    timezone: str


class Area(BaseModel):
    mode: Literal["all", "exact", "nearby"]
    ids: list[UUID]


class CoverageWindow(BaseModel):
    start: AwareDatetime
    end: AwareDatetime


class PromptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=2000)
    ] = ""
    window: LocalWindow | None = None
    coverage_camera_id: UUID | None = None
    camera_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=256)
    coverage_window: CoverageWindow | None = None
    area: Area | None = None
    meridiem: Literal["am", "pm"] | None = None
    overrides: list[Literal["time", "location"]] = []


def absolute_window(window: LocalWindow, timezone):
    if window.timezone != timezone:
        raise HTTPException(422, "Site time zone changed. Reload the site.")
    start = absolute_local(window.start, timezone)
    end = absolute_local(window.end, timezone)
    if end <= start:
        raise HTTPException(422, "Choose an end after the start.")
    return start, end


def absolute_local(value, timezone):
    local, error = _local_time(value.date(), value.time(), ZoneInfo(timezone))
    if error:
        raise HTTPException(422, error)
    return local.astimezone(ZoneInfo("UTC"))


def _filters(body, timezone, locations, previous=None):
    window = absolute_window(body.window, timezone) if body.window else None
    if body.coverage_window:
        if window:
            raise HTTPException(422, "Choose one search time window.")
        start, end = body.coverage_window.start, body.coverage_window.end
        if end <= start:
            raise HTTPException(422, "Choose an end after the start.")
        window = (start, end)
    area = body.area.model_dump(mode="json") if body.area else None
    if area:
        ids = set(area["ids"])
        if (
            bool(ids) == (area["mode"] == "all")
            or len(ids) != len(area["ids"])
            or not ids.issubset({str(row["id"]) for row in locations})
        ):
            raise HTTPException(422, "Choose site areas or all cameras.")
    inherited = None
    if previous and previous.get("time_range"):
        inherited = tuple(
            datetime.fromisoformat(previous["time_range"][key])
            for key in ("starts_at", "ends_at")
        )
    return dict(
        window=window,
        area=area,
        overrides=body.overrides,
        inherited=inherited,
        meridiem=body.meridiem,
    )


class ScopeEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    camera_ids: list[UUID] = Field(min_length=1, max_length=256)
    starts_at: AwareDatetime
    ends_at: AwareDatetime

    @model_validator(mode="after")
    def valid_range(self):
        if self.starts_at >= self.ends_at:
            raise ValueError("Search end must follow its start")
        if self.ends_at - self.starts_at > timedelta(days=31):
            raise ValueError("One search scope can cover at most 31 days")
        if len(set(self.camera_ids)) != len(self.camera_ids):
            raise ValueError("Camera IDs must be unique")
        return self


@router.get("/capabilities")
def get_capabilities(site: UUID, db: SessionDep):
    require_site(db, site)
    return {
        "site_id": str(site),
        "capabilities": [
            {
                "intent": "person_search",
                "state": "available",
                "evidence": "Search by photo or clothing. "
                "Bags and motion require your permission to omit.",
            },
            {
                "intent": "coverage_query",
                "state": "available",
                "evidence": "Registered recording catalogue and search coverage",
            },
            {
                "intent": "tracklet_statistics",
                "state": "available",
                "evidence": "Completed camera-local tracking segments",
            },
            {
                "intent": "object_search",
                "state": "unavailable",
                "reason": "No validated object detector or object tracking "
                "stage is installed.",
            },
            {
                "intent": "activity_search",
                "state": "unavailable",
                "reason": "No validated temporal activity model is installed.",
            },
            {
                "intent": "event_search",
                "state": "unavailable",
                "reason": "No validated persistence, occupancy, or entry-line "
                "model is configured.",
            },
            {
                "intent": "unique_person_count",
                "state": "unavailable",
                "reason": "Camera-local tracks are not reliable unique-person counts.",
            },
        ],
    }


def _site_context(db, site):
    row = (
        db.execute(
            text("SELECT timezone FROM archive_sites WHERE id=:site"), {"site": site}
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Unknown site")
    locations = (
        db.execute(
            text(
                "SELECT id,name,parent_id FROM archive_locations "
                "WHERE site_id=:site ORDER BY name,id"
            ),
            {"site": site},
        )
        .mappings()
        .all()
    )
    cameras = (
        db.execute(
            text(
                "SELECT id,name,location_id FROM archive_cameras "
                "WHERE site_id=:site ORDER BY name,id"
            ),
            {"site": site},
        )
        .mappings()
        .all()
    )
    preference = search_preference(db, site)
    require_available(preference)
    allowed = db.info.get("operator_cameras")
    if allowed is not None:
        cameras = [camera for camera in cameras if camera["id"] in allowed]
        places = {camera["location_id"] for camera in cameras}
        locations = [
            dict(place, parent_id=None) for place in locations if place["id"] in places
        ]
        if preference:
            from app.api.access import visible_edges

            preference = dict(
                preference, edges=visible_edges(preference["edges"] or [], allowed)
            )
    return (
        row["timezone"],
        [dict(item) for item in locations],
        [dict(item) for item in cameras],
        preference,
    )


def _record_search_map(interpretation, preference):
    revision = (preference["revision"] or 0) if preference else 0
    interpretation["topology_revision"] = revision
    interpretation["map_search_version"] = preference["version"] if preference else 0
    interpretation["topology_aware"] = bool(
        revision and interpretation.get("topology_aware")
    )


def _fingerprint(value):
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), default=str
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def _features(pinned_appearance=None):
    config = get_settings().model_config
    pipeline_path = Path(__file__).resolve().parents[2] / "configs/pipeline.yaml"
    pipeline = yaml.safe_load(pipeline_path.read_text(encoding="utf-8"))
    from app.reid.registry import archive_identity, archive_model
    from app.reid.registry import fingerprint as model_fingerprint
    from app.reid.semantic import MODEL as semantic_model

    try:
        if pinned_appearance is None:
            encoder = archive_model()
            appearance_model = model_fingerprint(encoder)
            tuned = "training" in encoder
        else:
            appearance_model, _ = archive_identity(pinned_appearance)
            tuned = pinned_appearance.startswith("stage2:")
    except ValueError as exc:
        raise HTTPException(
            503, "Archive appearance encoder unavailable or invalid."
        ) from exc

    tracking = _fingerprint(
        {
            "detector": config.get("detector", {}),
            "tracker": config.get("tracker", {}),
            "processing_config": pipeline,
            "sampling_fps": 2,
            "pipeline": "v2-person-track-sample-v1",
        }
    )
    return {
        "tracking": tracking,
        "appearance": (
            f"stage2:{appearance_model}:{tracking}"
            if tuned
            else _fingerprint(
                {"model": appearance_model, "tracking_pipeline": tracking}
            )
        ),
        "semantic": _fingerprint(
            {"model": semantic_model, "tracking_pipeline": tracking}
        ),
    }


def describe_input(parsed, revision):
    if not revision:
        parsed.pop("retrieval", None)
        parsed.pop("photo_revision", None)
        parsed["input_mode"] = "text"
        return
    if parsed.get("status") == "unsupported":
        parsed["photo_revision"] = revision
        return
    if parsed.get("intent") != "person_search":
        raise HTTPException(422, "Use a photo only for a person search.")
    attributes = parsed.get("attributes") or {}
    parsed["input_mode"] = (
        "combined"
        if parsed.get("appearance_phrase") or any(attributes.values())
        else "image"
    )
    parsed["photo_revision"] = revision
    parsed["retrieval"] = ranking_info(parsed["input_mode"])


def search_features(interpretation, pinned_appearance=None):
    mode = interpretation.get("input_mode", "text")
    if interpretation.get("photo_revision") and (
        mode not in ("image", "combined")
        or interpretation.get("retrieval") != ranking_info(mode)
    ):
        raise HTTPException(409, "Search ranking changed. Review a new plan.")
    features = (
        _features() if pinned_appearance is None else _features(pinned_appearance)
    )
    if interpretation.get("input_mode") == "image":
        features.pop("semantic")
    return features


def reviewed_preview(preview, interpretation):
    mode = interpretation.get("input_mode")
    if mode in ("image", "combined"):
        required = (
            "tracking and appearance"
            if mode == "image"
            else "tracking, appearance and text"
        )
        preview["index_requirement"] = (
            f"Only intervals with {required} indexes are included."
        )
        if not preview["can_submit"]:
            preview["reason"] = (
                "No usable indexed coverage. Review gaps or conflicting recordings."
            )
    return preview


def _limit_to_selection(parsed, body, cameras):
    scope = parsed["camera_scope"]
    if scope.get("basis") == "unavailable":
        return
    if body.camera_ids:
        selected = set(map(str, body.camera_ids))
        registered = {str(camera["id"]) for camera in cameras}
        if not selected <= registered:
            raise HTTPException(422, "Choose cameras registered to this site.")
        scope["included_camera_ids"] = sorted(
            selected.intersection(scope["included_camera_ids"])
        )
        scope["basis"] = "user_reviewed"
        scope["excluded_camera_ids"] = sorted(
            set(scope["excluded_camera_ids"]) | (registered - selected)
        )
        parsed["warnings"] = [
            warning
            for warning in parsed["warnings"]
            if "all site cameras" not in warning
        ]
    if parsed["status"] == "ready" and not scope["included_camera_ids"]:
        parsed["status"] = "clarification"
        parsed["clarifications"].append(
            "No cameras match. Review your camera and location filters."
        )
    _limit_to_coverage_camera(parsed, body.coverage_camera_id, cameras)


def _limit_to_coverage_camera(parsed, camera_id, cameras):
    if camera_id is None:
        return
    camera = str(camera_id)
    if camera not in {str(row["id"]) for row in cameras}:
        raise HTTPException(422, "Choose a camera registered at this site.")
    if parsed["status"] != "ready":
        return
    scope = parsed["camera_scope"]
    if camera not in scope["included_camera_ids"]:
        scope["included_camera_ids"] = []
        parsed["status"] = "clarification"
        parsed["clarifications"].append(
            "The requested location excludes the camera selected in Coverage. "
            "Remove that camera filter or choose its location."
        )
        return
    scope["excluded_camera_ids"] = [
        str(row["id"]) for row in cameras if str(row["id"]) != camera
    ]
    parsed["warnings"] = [
        message for message in parsed["warnings"] if "all site cameras" not in message
    ]
    scope["included_camera_ids"] = [camera]
    scope["basis"] = "user_reviewed"


def _requested_mode(prompt):
    mode = followup_mode(prompt)
    if mode == "conflict":
        raise HTTPException(422, "Should I keep the photo or use text only?")
    return mode


def _apply_mode(parsed, mode, revision):
    if mode == "image":
        if not revision:
            raise HTTPException(422, "Choose a photo before switching to image only.")
        parsed.pop("appearance", None)
        parsed["appearance_phrase"] = ""
        parsed["attributes"] = {"colors": [], "clothing": []}
    elif mode == "text" and not (
        parsed.get("appearance_phrase")
        or any((parsed.get("attributes") or {}).values())
    ):
        raise HTTPException(422, "Describe the person before switching to text only.")


class InitialRequest(PromptRequest):
    draft_prompt: Prompt | None = None


@router.post("")
def plan_prompt(site: UUID, body: InitialRequest, db: SessionDep, http: Request):
    timezone, locations, cameras, topology = _site_context(db, site)
    mode = _requested_mode(body.prompt) if body.draft_prompt else None
    revision = None if mode == "text" else photo_revision(site, http)
    if not body.prompt and not revision:
        raise HTTPException(422, "Add a photo or describe the person.")

    def parse_turn(prompt, turn=0, inherited=None):
        options = _filters(body, timezone, locations)
        if inherited:
            options["inherited"] = (inherited["starts_at"], inherited["ends_at"])
        return interpret(
            prompt,
            timezone,
            locations,
            cameras,
            (topology["edges"] or []) if topology else [],
            map_enabled=bool(topology and topology["revision"]),
            has_photo=bool(revision),
            appearance_turn=turn,
            **options,
        )

    turns = []
    if body.draft_prompt:
        # Reinterpret the operator's words. Never accept client-derived interpretations.
        previous = parse_turn(body.draft_prompt)
        turns.append({"role": "user", "prompt": body.draft_prompt})
        parsed = parse_turn(body.prompt, 1, previous.get("time_range"))
        parsed = merge_followup(previous, parsed, body.prompt)
        _apply_mode(parsed, mode, revision)
        if previous.get("omitted") and not body.prompt.lower().startswith(
            ("actually", "instead", "replace")
        ):
            parsed["omitted"] = list(
                dict.fromkeys(previous["omitted"] + parsed.get("omitted", []))
            )
        if previous.get("limitations") and not (
            parsed.get("appearance_phrase")
            and body.prompt.lower().startswith(("actually", "instead", "replace"))
        ):
            parsed["limitations"] = previous["limitations"] + parsed["limitations"]
            parsed["status"] = "unsupported"
        if (
            previous.get("clarifications")
            and not previous.get("camera_scope", {}).get("included_camera_ids")
            and parsed["camera_scope"]["included_camera_ids"] == []
        ):
            parsed["clarifications"].extend(previous["clarifications"])
        if parsed["status"] != "unsupported" and not parsed.get("camera_scope", {}).get(
            "included_camera_ids"
        ):
            parsed["clarifications"].append("Choose at least one camera.")
            parsed["status"] = (
                "clarification" if not parsed["limitations"] else "unsupported"
            )
    else:
        parsed = parse_turn(body.prompt)
    _limit_to_selection(parsed, body, cameras)
    describe_input(parsed, revision)
    _record_search_map(parsed, topology)
    if parsed["status"] != "ready":
        return {
            "status": parsed["status"],
            "interpretation": parsed,
            "processing": None,
        }

    if parsed["intent"] in {"tracklet_statistics", "coverage_query"}:
        return _report(site, db, parsed)

    return _review(
        site,
        db,
        parsed,
        body.prompt,
        [
            *turns,
            {"role": "user", "prompt": body.prompt, "input_mode": parsed["input_mode"]},
        ],
    )


def _report(site, db, parsed):
    start = datetime.fromisoformat(str(parsed["time_range"]["starts_at"]))
    end = datetime.fromisoformat(str(parsed["time_range"]["ends_at"]))
    scope = {
        "camera_ids": parsed["camera_scope"]["included_camera_ids"],
        "starts_at": start,
        "ends_at": end,
    }
    if parsed["intent"] == "coverage_query":
        try:
            inspection = inspect_scope(
                db,
                site,
                {
                    **scope,
                    "camera_ids": [UUID(value) for value in scope["camera_ids"]],
                    "features": {"tracking": "coverage-only"},
                },
            )
        except (ValueError, OverflowError) as error:
            raise HTTPException(422, str(error)) from error
        return {
            "status": "coverage_report",
            "interpretation": parsed,
            "coverage": inspection["coverage"],
            "unavailable_recordings": inspection["unavailable_recordings"],
            "processing": None,
        }

    if parsed["intent"] == "tracklet_statistics":
        try:
            inspection = inspect_scope(
                db,
                site,
                {
                    **scope,
                    "camera_ids": [UUID(value) for value in scope["camera_ids"]],
                    "features": {"tracking": "coverage-only"},
                },
            )
        except (ValueError, OverflowError) as error:
            raise HTTPException(422, str(error)) from error
        rows = (
            db.execute(
                text(
                    """SELECT cam.id::text AS camera_id, cam.name AS camera,
                    count(DISTINCT t.id)::integer AS tracklets,
                    count(DISTINCT fw.id)::integer AS completed_tracking_segments
                FROM archive_cameras cam
                LEFT JOIN archive_channel_bindings binding
                    ON binding.site_id=cam.site_id AND binding.camera_id=cam.id
                    AND binding.active && tstzrange(
                        CAST(:starts_at AS timestamptz),
                        CAST(:ends_at AS timestamptz), '[)')
                LEFT JOIN archive_recording_revisions recording
                    ON recording.site_id=binding.site_id
                    AND recording.binding_id=binding.id
                LEFT JOIN archive_revision_status revision_status
                    ON revision_status.site_id=recording.site_id
                    AND revision_status.revision_id=recording.id
                    AND revision_status.current_revision
                    AND revision_status.available
                LEFT JOIN archive_segments seg
                    ON seg.site_id=revision_status.site_id
                    AND seg.revision_id=revision_status.revision_id
                    AND seg.starts_at < CAST(:ends_at AS timestamptz)
                    AND seg.ends_at > CAST(:starts_at AS timestamptz)
                LEFT JOIN archive_feature_work fw
                    ON fw.site_id=seg.site_id AND fw.segment_id=seg.id
                    AND fw.stage='tracking' AND fw.state='complete'
                LEFT JOIN archive_tracks t
                    ON t.site_id=fw.site_id AND t.work_id=fw.id
                    AND seg.starts_at + t.start_us * interval '1 microsecond'
                        < CAST(:ends_at AS timestamptz)
                    AND seg.starts_at + t.end_us * interval '1 microsecond'
                        >= CAST(:starts_at AS timestamptz)
                WHERE cam.site_id=:site
                  AND cam.id::text=ANY(CAST(:camera_ids AS text[]))
                GROUP BY cam.id,cam.name ORDER BY cam.name,cam.id"""
                ),
                {
                    "site": site,
                    "camera_ids": scope["camera_ids"],
                    "starts_at": start,
                    "ends_at": end,
                },
            )
            .mappings()
            .all()
        )
        measured = sum(row["completed_tracking_segments"] for row in rows)
        stat_name = parsed["statistic"]
        leaders = []
        if stat_name == "observed_person_tracklet_leader" and rows:
            measured_rows = [row for row in rows if row["completed_tracking_segments"]]
            values = [row["tracklets"] for row in measured_rows]
            high = (min if parsed.get("fewest") else max)(values, default=None)
            if high is not None:
                leaders = [
                    dict(row) for row in measured_rows if row["tracklets"] == high
                ]
            sign = 1 if parsed.get("fewest") else -1
            rows = sorted(
                rows, key=lambda row: (sign * row["tracklets"], row["camera"])
            )
        return {
            "status": "tracklet_statistics" if measured else "insufficient_index",
            "interpretation": parsed,
            "statistic": {
                "name": stat_name,
                "unit": "camera-local tracklets",
                "total_tracklets": sum(row["tracklets"] for row in rows),
                "by_camera": [dict(row) for row in rows],
                "leaders": leaders,
                "completed_tracking_segments": measured,
                "coverage": inspection["coverage"],
                "limitations": [
                    "Each camera counts distinct track IDs overlapping the "
                    "whole selected interval. This measures recorded activity, "
                    "not simultaneous occupancy or unique people.",
                    "Counts may include the same person on multiple cameras.",
                    "Missing coverage and unindexed segments can lower the "
                    "observed count.",
                ],
            },
            "processing": None,
        }


def require_reviewed(parsed):
    if (
        parsed.get("status") != "ready"
        or parsed.get("limitations")
        or (parsed.get("omitted") and not parsed.get("reduction_approved"))
    ):
        raise HTTPException(409, "Review the supported details before continuing.")


def _review(site, db, parsed, prompt, conversation, *, approved=False):
    """Only a validated decision can create a runnable reduced plan."""
    parsed.pop("upper_color", None)
    parsed.pop("garment_check", None)
    if color := upper_color(parsed):
        parsed["upper_color"] = color
        if garment := simple_garment(parsed):
            parsed["garment_check"] = garment
    pending = bool(parsed.get("omitted")) and not approved
    parsed.pop("reduction_approved", None)
    if pending and not (
        parsed.get("photo_revision") or parsed.get("appearance_phrase")
    ):
        parsed["status"] = "unsupported"
        parsed["limitations"].append(
            "Add a photo or describe clothing. Bags and motion cannot be verified."
        )
        return {"status": "unsupported", "interpretation": parsed, "processing": None}
    if approved:
        parsed["reduction_approved"] = True
    times = parsed["time_range"]
    request = PlanRequest(
        camera_ids=parsed["camera_scope"]["included_camera_ids"],
        starts_at=times["starts_at"],
        ends_at=times["ends_at"],
        features=search_features(parsed),
    )
    allowed = db.info.get("operator_cameras")
    if allowed is not None and not set(request.camera_ids) <= allowed:
        raise HTTPException(403, "Review the assigned cameras again")
    preview = reviewed_preview(make_indexed_plan(site, request, db), parsed)
    if pending:
        parsed["status"] = "needs_approval"
        token = uuid4()
        # Canonicalize timestamps and UUIDs exactly as persisted in JSONB.
        parsed = json.loads(
            json.dumps(
                parsed,
                default=lambda v: v.isoformat() if isinstance(v, datetime) else str(v),
            )
        )

    conversation = [
        *conversation,
        {
            "role": "assistant",
            "prompt": "Review the details that cannot be verified."
            if pending
            else "Review the proposed scope and coverage.",
        },
    ]
    if pending:
        parsed["decision_digest"] = _fingerprint(
            [site, preview["id"], token, parsed, prompt or None, conversation]
        )
    db.execute(
        text("""UPDATE archive_processing_plans
        SET local_owner=:owner, original_prompt=:prompt,
            interpretation=CAST(:data AS jsonb),
            topology_revision=:revision, prompt_turns=CAST(:turns AS jsonb)
        WHERE site_id=:site AND id=:plan"""),
        dict(
            site=site,
            plan=preview["id"],
            owner=db.info.get("operator_name"),
            prompt=prompt or None,
            data=json.dumps(
                parsed,
                default=lambda v: v.isoformat() if isinstance(v, datetime) else str(v),
            ),
            revision=parsed["topology_revision"],
            turns=json.dumps(conversation),
        ),
    )
    db.commit()
    result = dict(interpretation=parsed, conversation=conversation)
    if pending:
        parsed.pop("decision_digest")
        return {
            **result,
            "status": "needs_approval",
            "processing": None,
            "execution_available": False,
            "decision": dict(
                draft_id=preview["id"],
                token=token,
                omitted=parsed["omitted"],
                expires_at=preview["expires_at"],
            ),
        }
    return {
        **result,
        "status": "ready_with_gaps"
        if any(row["missing_seconds"] > 0 for row in preview["coverage"])
        else "ready",
        "processing": {**preview, "plan_id": preview["id"]},
        "execution_available": preview["can_submit"],
        "message": preview.get(
            "index_requirement",
            "Search uses the reviewed indexed intervals. "
            "Set indexing schedules in Setup.",
        ),
    }


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: UUID
    omitted: list[str]


@router.post("/{plan}/supported")
def approve_supported(
    site: UUID, plan: UUID, body: Decision, db: SessionDep, http: Request
):
    require_site(db, site)
    row = (
        db.execute(
            text("""SELECT interpretation, original_prompt, prompt_turns
      FROM archive_processing_plans WHERE site_id=:site AND id=:plan
      AND expires_at>clock_timestamp() AND interpretation->>'status'='needs_approval'
      FOR UPDATE"""),
            dict(site=site, plan=plan),
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise HTTPException(
            409, "This review expired or was already used. Review again."
        )
    parsed = dict(row["interpretation"])
    digest = parsed.pop("decision_digest", None)
    if body.omitted != parsed["omitted"] or digest != _fingerprint(
        [site, plan, body.token, parsed, row["original_prompt"], row["prompt_turns"]]
    ):
        raise HTTPException(409, "Search details changed. Review again.")
    photo_revision(site, http, parsed)
    topology = search_preference(db, site)
    require_available(topology)
    if parsed["map_search_version"] != (topology["version"] if topology else 0):
        raise HTTPException(409, "The camera map changed. Review again.")
    db.execute(
        text("""UPDATE archive_processing_plans SET expires_at=clock_timestamp()
       WHERE site_id=:site AND id=:plan"""),
        dict(site=site, plan=plan),
    )
    parsed["status"] = "ready"
    return _review(
        site, db, parsed, row["original_prompt"], row["prompt_turns"], approved=True
    )


class FollowUpRequest(PromptRequest):
    prompt: Prompt
    preserve_cameras: bool = False


@router.post("/{plan}/follow-up")
def refine_prompt(
    site: UUID, plan: UUID, body: FollowUpRequest, db: SessionDep, http: Request
):
    previous_row = (
        db.execute(
            text(
                "SELECT original_prompt,interpretation,prompt_turns "
                "FROM archive_processing_plans "
                "WHERE site_id=:site AND id=:plan AND (original_prompt IS NOT NULL "
                "OR interpretation->>'photo_revision' IS NOT NULL)"
            ),
            {"site": site, "plan": plan},
        )
        .mappings()
        .one_or_none()
    )
    if previous_row is None:
        raise HTTPException(404, "Unknown prompt search plan")
    require_reviewed(previous_row["interpretation"])
    mode = _requested_mode(body.prompt)
    revision = (
        None
        if mode == "text"
        else photo_revision(site, http, previous_row["interpretation"] or {})
    )
    conversation = list(previous_row["prompt_turns"] or [])
    if not conversation and previous_row["original_prompt"]:
        conversation.append({"role": "user", "prompt": previous_row["original_prompt"]})
    conversation.append({"role": "user", "prompt": body.prompt})
    timezone, locations, cameras, topology = _site_context(db, site)
    parsed = interpret(
        body.prompt,
        timezone,
        locations,
        cameras,
        (topology["edges"] or []) if topology else [],
        map_enabled=bool(topology and topology["revision"]),
        has_photo=bool(revision),
        appearance_turn=sum(turn["role"] == "user" for turn in conversation) - 1,
        **_filters(body, timezone, locations, previous_row["interpretation"]),
    )
    interpretation = merge_followup(
        dict(previous_row["interpretation"] or {}), parsed, body.prompt
    )
    previous = previous_row["interpretation"] or {}
    if not (
        parsed.get("appearance_phrase")
        and body.prompt.lower().startswith(("instead ", "actually "))
    ):
        interpretation["omitted"] = list(
            dict.fromkeys(previous.get("omitted", []) + parsed.get("omitted", []))
        )
    _apply_mode(interpretation, mode, revision)
    describe_input(interpretation, revision)
    preserve_cameras = (
        body.preserve_cameras
        and parsed["camera_scope"]["basis"] == "all_site_cameras"
        and previous.get("camera_scope", {}).get("basis") == "user_reviewed"
    )
    if preserve_cameras:
        interpretation["camera_scope"] = previous["camera_scope"]
    _limit_to_selection(interpretation, body, cameras)
    _record_search_map(interpretation, topology)
    if (
        not preserve_cameras
        and body.area is None
        and previous.get("map_search_version") != interpretation["map_search_version"]
        and interpretation["status"] != "unsupported"
    ):
        interpretation["status"] = "clarification"
        interpretation["clarifications"].append(
            "The search map setting changed. Choose an exact location, nearby "
            "locations, or all cameras to review the new scope."
        )
    if interpretation["status"] != "ready":
        details = interpretation.get("clarifications", []) + interpretation.get(
            "limitations", []
        )
        conversation.append(
            {
                "role": "assistant",
                "prompt": " ".join(details) or "Please refine the request.",
            }
        )
        db.execute(
            text(
                "UPDATE archive_processing_plans "
                "SET prompt_turns=CAST(:turns AS jsonb) "
                "WHERE site_id=:site AND id=:plan"
            ),
            {"turns": json.dumps(conversation), "site": site, "plan": plan},
        )
        db.commit()
        return {
            "status": interpretation["status"],
            "interpretation": interpretation,
            "conversation": conversation,
            "context_plan_id": str(plan),
            "processing": None,
        }

    camera_ids = [
        UUID(value) for value in interpretation["camera_scope"]["included_camera_ids"]
    ]
    if not camera_ids:
        interpretation["status"] = "clarification"
        interpretation["clarifications"].append(
            "The refined camera scope is empty. Add a registered camera or location."
        )
        conversation.append(
            {
                "role": "assistant",
                "prompt": interpretation["clarifications"][-1],
            }
        )
        db.execute(
            text(
                "UPDATE archive_processing_plans "
                "SET prompt_turns=CAST(:turns AS jsonb) "
                "WHERE site_id=:site AND id=:plan"
            ),
            {"turns": json.dumps(conversation), "site": site, "plan": plan},
        )
        db.commit()
        return {
            "status": "clarification",
            "interpretation": interpretation,
            "conversation": conversation,
            "context_plan_id": str(plan),
            "processing": None,
        }
    if interpretation["intent"] in {"tracklet_statistics", "coverage_query"}:
        return {**_report(site, db, interpretation), "conversation": conversation}
    return _review(
        site, db, interpretation, previous_row["original_prompt"], conversation
    )


@router.get("/{plan}")
def get_plan(site: UUID, plan: UUID, db: SessionDep, http: Request):
    row = (
        db.execute(
            text(
                "SELECT id,scope,expires_at,original_prompt,interpretation,"
                "topology_revision,prompt_turns FROM archive_processing_plans "
                "WHERE site_id=:site AND id=:plan"
            ),
            {"site": site, "plan": plan},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Unknown search plan")
    photo_revision(site, http, row["interpretation"] or {})
    return dict(row)


@router.post("/{plan}/scope")
def revise_scope(
    site: UUID, plan: UUID, body: ScopeEdit, db: SessionDep, http: Request
):
    original = (
        db.execute(
            text(
                "SELECT original_prompt,interpretation,prompt_turns "
                "FROM archive_processing_plans "
                "WHERE site_id=:site AND id=:plan AND (original_prompt IS NOT NULL "
                "OR interpretation->>'photo_revision' IS NOT NULL)"
            ),
            {"site": site, "plan": plan},
        )
        .mappings()
        .one_or_none()
    )
    if original is None:
        raise HTTPException(404, "Unknown prompt search plan")
    photo_revision(site, http, original["interpretation"] or {})
    timezone, _, cameras, topology = _site_context(db, site)
    allowed = {camera["id"] for camera in cameras}
    if not set(body.camera_ids) <= allowed:
        raise HTTPException(422, "Choose cameras registered to this site")
    require_reviewed(original["interpretation"])
    interpretation = dict(original["interpretation"])
    if interpretation.get("map_search_version", 0) != (
        topology["version"] if topology else 0
    ) or (interpretation.get("topology_revision") or 0) != (
        (topology["revision"] or 0) if topology else 0
    ):
        raise HTTPException(409, "The camera map changed. Review the search again.")
    excluded = interpretation["camera_scope"].get("excluded_camera_ids", [])
    if set(map(str, body.camera_ids)).intersection(excluded):
        raise HTTPException(
            422, "Remove the exclusion or Coverage filter before adding this camera."
        )
    interpretation["camera_scope"] = {
        "included_camera_ids": [str(item) for item in body.camera_ids],
        "excluded_camera_ids": excluded,
        "basis": "user_reviewed",
    }
    interpretation["time_range"] = {
        "starts_at": body.starts_at,
        "ends_at": body.ends_at,
        "timezone": timezone,
        "source": "user_reviewed",
    }
    _record_search_map(interpretation, topology)
    interpretation["topology_aware"] = False
    return _review(
        site,
        db,
        interpretation,
        original["original_prompt"],
        original["prompt_turns"]
        or [{"role": "user", "prompt": original["original_prompt"]}],
    )
