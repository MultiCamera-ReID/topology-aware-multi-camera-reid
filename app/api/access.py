"""Local installation access. The packaged API always enables this dependency."""

import hashlib
import os
import secrets
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import text

from app.api.runs import SessionDep

router = APIRouter(prefix="/v2/access")
COOKIE = (
    "personreid_session_"
    + hashlib.sha256(os.getenv("PERSONREID_ORIGIN", "").encode()).hexdigest()[:12]
)
WORKER_PATHS = ("/v2/processing/", "/v1/semantic-worker/", "/v1/image-worker/")


def enabled():
    return os.getenv("PERSONREID_ACCESS", "development") != "development"


def password_hash(value, salt=None):
    salt = salt or secrets.token_hex(16)
    key = hashlib.scrypt(
        value.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=3, maxmem=64 * 1024**2
    )
    return salt + "." + key.hex()


def session_digest(request):
    return hashlib.sha256(request.cookies.get(COOKIE, "").encode()).hexdigest()


def event(db, actor, action, outcome):
    db.execute(
        text(
            "INSERT INTO local_access_events(actor,action,outcome) "
            "VALUES (:actor,:action,:outcome)"
        ),
        {"actor": actor, "action": action, "outcome": outcome},
    )


def authorize(request: Request, db: SessionDep):
    if not enabled():
        return
    path = request.scope["route"].path
    if path in ("/health", "/v1/ready"):
        return
    if path.startswith(WORKER_PATHS):
        key = os.environ.get("PERSONREID_WORKER_KEY")
        if not key or not secrets.compare_digest(
            request.headers.get("authorization", "").encode(),
            ("Bearer " + key).encode(),
        ):
            raise HTTPException(401, "Worker credential required")
        return
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if origin and origin != os.environ.get("PERSONREID_ORIGIN"):
            raise HTTPException(403, "Open PersonReId from its installation address")
    if path in ("/v2/access/session", "/v2/access/login"):
        return
    account = current(request, db)
    if not account:
        raise HTTPException(401, "Sign in to PersonReId")
    request.state.session_digest = session_digest(request)
    request.state.actor = account["username"]
    if path == "/v2/access/logout":
        return
    if account["role"] == "admin":
        if request.method not in ("GET", "HEAD") or "/journeys" in path:
            audit_access(request, db, path, "allowed")
        return
    if account["role"] == "operator":
        if path == "/v2/access/assigned" and request.method == "GET":
            return
        if authorize_search(request, db, path, account):
            if request.method not in ("GET", "HEAD"):
                audit_access(request, db, path, "allowed")
            return
    if account["role"] == "operator" and request.method == "GET":
        if path == "/v2/access/recordings":
            return
        if path in {
            "/v2/sites/{site}/archive/{revision}/stream",
            "/v2/sites/{site}/archive/{revision}/playback",
        }:
            try:
                site = UUID(str(request.path_params["site"]))
                revision = UUID(str(request.path_params["revision"]))
            except ValueError:
                raise HTTPException(404, "Unknown recording") from None
            if db.scalar(
                text(
                    "SELECT 1 " + RECORDINGS + " AND r.site_id=:site AND r.id=:revision"
                ),
                {"user": request.state.actor, "site": site, "revision": revision},
            ):
                return
    audit_access(request, db, path, "denied")
    raise HTTPException(403, "This account does not have access")


def current(request, db):
    return (
        db.execute(
            text("""
        SELECT a.username,a.role,a.can_search FROM local_sessions s
        JOIN local_accounts a USING(username)
        WHERE s.digest=:digest AND a.enabled AND s.expires_at>now()
    """),
            {"digest": session_digest(request)},
        )
        .mappings()
        .first()
    )


class Login(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,48}$")
    password: SecretStr = Field(min_length=1, max_length=256)
    setup_code: SecretStr | None = Field(default=None, max_length=128)


@router.get("/session")
def session(request: Request, response: Response, db: SessionDep):
    response.headers["Cache-Control"] = "no-store"
    if not enabled():
        return {"mode": "development"}
    user = current(request, db)
    if user:
        return {"mode": "signed-in", **user}
    exists = db.scalar(text("SELECT EXISTS(SELECT 1 FROM local_accounts)"))
    return {"mode": "login" if exists else "setup"}


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: SessionDep):
    if not enabled():
        raise HTTPException(404)
    username = body.username.lower()
    password = body.password.get_secret_value()
    db.execute(text("SELECT pg_advisory_xact_lock(7351021)"))
    failures = db.scalar(
        text("""SELECT count(*) FROM local_access_events
        WHERE action='login' AND outcome='denied'
        AND occurred_at > now()-interval '1 minute'""")
    )
    if failures >= 8:
        raise HTTPException(429, "Too many attempts. Try again in a minute.")
    first = not db.scalar(text("SELECT EXISTS(SELECT 1 FROM local_accounts)"))
    if first:
        code = os.environ.get("PERSONREID_SETUP_CODE")
        if (
            not code
            or not body.setup_code
            or not secrets.compare_digest(
                body.setup_code.get_secret_value().encode(), code.encode()
            )
        ):
            event(db, "anonymous", "login", "denied")
            db.commit()
            raise HTTPException(403, "Check your installation code")
        if len(password) < 12:
            raise HTTPException(422, "Use at least 12 characters")
        db.execute(
            text(
                "INSERT INTO local_accounts(username,password_hash,role,enabled) "
                "VALUES (:name,:password,'admin',true)"
            ),
            {"name": username, "password": password_hash(password)},
        )
        event(db, username, "create_admin", "ok")
    else:
        expected = db.scalar(
            text(
                "SELECT password_hash FROM local_accounts "
                "WHERE username=:user AND enabled"
            ),
            {"user": username},
        )
        actual = password_hash(password, expected.split(".")[0] if expected else None)
        if not expected or not secrets.compare_digest(actual, expected):
            event(db, "anonymous", "login", "denied")
            db.commit()
            raise HTTPException(401, "Check your username and password")
    token = secrets.token_urlsafe(32)
    db.execute(
        text("DELETE FROM local_sessions WHERE expires_at<=now() OR digest=:old"),
        {"old": session_digest(request)},
    )
    db.execute(
        text(
            "INSERT INTO local_sessions VALUES (:digest,:user,now()+interval '8 hours')"
        ),
        {"digest": hashlib.sha256(token.encode()).hexdigest(), "user": username},
    )
    event(db, username, "login", "ok")
    db.commit()
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=28800)
    return {"mode": "signed-in", "username": username}


@router.post("/logout")
def logout(request: Request, response: Response, db: SessionDep):
    if not enabled():
        raise HTTPException(404)
    digest = request.state.session_digest
    db.execute(
        text("DELETE FROM local_sessions WHERE digest=:digest"), {"digest": digest}
    )
    event(db, request.state.actor, "logout", "ok")
    db.commit()
    forget_photos(digest)
    response.delete_cookie(COOKIE, httponly=True, samesite="strict")
    return {"mode": "login"}


RECORDINGS = """
    FROM local_camera_grants g
    JOIN archive_sites s ON s.id=g.site_id AND s.site_kind='standard'
    JOIN archive_cameras c ON c.site_id=g.site_id AND c.id=g.camera_id
    JOIN archive_channel_bindings b ON b.site_id=g.site_id AND b.camera_id=c.id
    JOIN archive_recording_revisions r ON r.site_id=g.site_id AND r.binding_id=b.id
    JOIN archive_revision_status st ON st.site_id=r.site_id AND st.revision_id=r.id
    WHERE g.username=:user AND st.current_revision AND st.available
"""


@router.get("/recordings")
def recordings(
    request: Request, db: SessionDep, offset: int = 0, site: UUID | None = None
):
    if not enabled():
        raise HTTPException(404)
    return (
        db.execute(
            text(
                """
        SELECT r.id,r.site_id,r.starts_at,r.ends_at,c.name AS camera,
               s.name AS site,s.timezone
        """
                + RECORDINGS
                + """
        AND (CAST(:site AS uuid) IS NULL OR r.site_id=CAST(:site AS uuid))
        ORDER BY r.starts_at DESC,r.id LIMIT 100 OFFSET :offset
    """
            ),
            {"site": site, "user": request.state.actor, "offset": max(offset, 0)},
        )
        .mappings()
        .all()
    )


class Operator(BaseModel):
    can_search: bool = False
    username: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,48}$")
    password: SecretStr | None = Field(default=None, min_length=12, max_length=256)
    cameras: set[UUID] = Field(max_length=512)


@router.get("/operators")
def operators(db: SessionDep):
    if not enabled():
        raise HTTPException(404)
    cameras = (
        db.execute(
            text("""
        SELECT c.id,c.name,s.name AS site FROM archive_cameras c
        JOIN archive_sites s ON c.site_id=s.id WHERE s.site_kind='standard'
        ORDER BY s.name,c.name,c.id
    """)
        )
        .mappings()
        .all()
    )
    accounts = (
        db.execute(
            text("""
        SELECT a.username,a.enabled,a.can_search,
            coalesce(array_agg(g.camera_id) FILTER(WHERE g.camera_id IS NOT NULL),
                     ARRAY[]::uuid[]) AS cameras
        FROM local_accounts a LEFT JOIN local_camera_grants g USING(username)
        WHERE a.role='operator' GROUP BY a.username ORDER BY a.username
    """)
        )
        .mappings()
        .all()
    )
    return {"accounts": accounts, "cameras": cameras}


@router.post("/operators")
def save_operator(body: Operator, request: Request, db: SessionDep):
    if not enabled():
        raise HTTPException(404)
    name = body.username.lower()
    db.execute(text("SELECT pg_advisory_xact_lock(7351021)"))
    role = db.scalar(
        text("SELECT role FROM local_accounts WHERE username=:name FOR UPDATE"),
        {"name": name},
    )
    params = {"name": name, "enabled": bool(body.cameras)}
    if body.password is not None:
        if role or not body.cameras:
            raise HTTPException(409, "Choose a new username and at least one camera")
        db.execute(
            text("""
            INSERT INTO local_accounts(username,password_hash,role,enabled)
            VALUES (:name,:hash,'operator',true)
        """),
            {**params, "hash": password_hash(body.password.get_secret_value())},
        )
    elif role != "operator":
        raise HTTPException(409, "Choose an existing operator")
    else:
        db.execute(
            text("UPDATE local_accounts SET enabled=:enabled WHERE username=:name"),
            params,
        )
    db.execute(
        text("UPDATE local_accounts SET can_search=:search WHERE username=:name"),
        {"name": name, "search": body.can_search and bool(body.cameras)},
    )
    db.execute(text("DELETE FROM local_camera_grants WHERE username=:name"), params)
    if body.cameras:
        granted = db.execute(
            text("""
            INSERT INTO local_camera_grants(username,site_id,camera_id)
            SELECT :name,c.site_id,c.id FROM archive_cameras c
            JOIN archive_sites s ON s.id=c.site_id WHERE s.site_kind='standard'
            AND c.id=ANY(CAST(:ids AS uuid[])) RETURNING camera_id
        """),
            {**params, "ids": list(body.cameras)},
        ).all()
        if len(granted) != len(body.cameras):
            db.rollback()
            raise HTTPException(409, "Camera availability changed. Reopen Operators.")
    # Reassignment must also revoke old plans, including their previous
    # camera names and excluded cameras, even if the new grants overlap.
    db.execute(
        text(
            "UPDATE archive_processing_plans SET local_owner=NULL "
            "WHERE local_owner=:name"
        ),
        params,
    )
    revoked = db.scalars(
        text("DELETE FROM local_sessions WHERE username=:name RETURNING digest"), params
    ).all()
    action = "create" if not role else ("update" if body.cameras else "disable")
    event(
        db,
        request.state.actor,
        f"{action}_operator {name} cameras={len(body.cameras)} "
        f"search={bool(body.cameras) and body.can_search}",
        "ok",
    )
    db.commit()
    for digest in revoked:
        forget_photos(digest)
    return {"username": name, "enabled": bool(body.cameras)}


def audit_access(request, db, path, outcome):
    # Only route templates and validated resource UUIDs belong in the audit trail.
    ids = []
    for key, value in request.path_params.items():
        try:
            ids.append(f"{key}={UUID(str(value))}")
        except ValueError:
            continue
    event(db, request.state.actor, " ".join([request.method, path, *ids]), outcome)
    db.commit()


SEARCH_ROUTES = {
    "GET": {
        "/indexing-schedules/search-times",
        "/search-plans/capabilities",
        "/search-requests/{request}/results",
        "/search-requests/{request}/results/{media}/image",
        "/work-requests/{request}",
    },
    "POST": {
        "/search-plans",
        "/search-plans/{plan}/submit",
        "/search-plans/{plan}/supported",
        "/search-plans/{plan}/scope",
        "/search-plans/{plan}/follow-up",
        "/search-photo/detect",
        "/search-photo/clear",
    },
    "PUT": {"/search-photo"},
}


def authorize_search(request, db, path, account):
    prefix = "/v2/sites/{site}"
    if not path.startswith(prefix):
        return False
    route = path[len(prefix) :]
    coverage = route == "/indexing-schedules/coverage" and request.method == "GET"
    if not coverage and (
        not account.get("can_search")
        or route not in SEARCH_ROUTES.get(request.method, ())
    ):
        return False
    try:
        params = {key: UUID(str(value)) for key, value in request.path_params.items()}
    except ValueError:
        return False
    params["user"] = account["username"]
    allowed = set(
        db.scalars(
            text("""
        SELECT g.camera_id FROM local_camera_grants g
        JOIN archive_sites s ON s.id=g.site_id AND s.site_kind='standard'
        WHERE g.site_id=:site AND g.username=:user
    """),
            params,
        )
    )
    if not allowed:
        return False
    # Never open another user's review, even with overlapping camera assignments.
    if "plan" in params or "request" in params:
        target = (
            "p.id=:plan"
            if "plan" in params
            else """p.id=(
            SELECT plan_id FROM archive_processing_requests
            WHERE site_id=:site AND id=:request)"""
        )
        scope = db.scalar(
            text(
                """
            SELECT p.scope FROM archive_processing_plans p
            WHERE p.site_id=:site AND p.local_owner=:user AND """
                + target
            ),
            params,
        )
        if (
            not scope
            or not scope.get("camera_ids")
            or not set(scope["camera_ids"]) <= set(map(str, allowed))
        ):
            return False
    db.info["operator_cameras"] = allowed
    db.info["operator_name"] = account["username"]
    return True


@router.get("/assigned")
def assigned(request: Request, db: SessionDep):
    if not enabled():
        raise HTTPException(404)
    return (
        db.execute(
            text("""
        SELECT s.id AS site_id,s.name AS site,s.timezone,c.id,c.name,c.location_id,
               l.name AS location
        FROM local_camera_grants g
        JOIN archive_sites s ON s.id=g.site_id AND s.site_kind='standard'
        JOIN archive_cameras c ON c.site_id=g.site_id AND c.id=g.camera_id
        LEFT JOIN archive_locations l ON l.site_id=s.id AND l.id=c.location_id
        WHERE g.username=:user ORDER BY s.name,s.id,c.name,c.id
    """),
            {"user": request.state.actor},
        )
        .mappings()
        .all()
    )


@router.get("/events")
def events(db: SessionDep):
    if not enabled():
        raise HTTPException(404)
    return (
        db.execute(
            text("""
        SELECT id,occurred_at,actor,action,outcome FROM local_access_events
        ORDER BY id DESC LIMIT 100
    """)
        )
        .mappings()
        .all()
    )


def visible_edges(edges, allowed):
    ids = set(map(str, allowed))
    return [
        edge
        for edge in edges
        if str(edge.get("source_camera_id")) in ids
        and str(edge.get("target_camera_id")) in ids
    ]


def forget_photos(digest):
    from app.api.search_photos import photos

    with photos.lock:
        for key in list(photos.items):
            if key.startswith(digest + "."):
                del photos.items[key]
