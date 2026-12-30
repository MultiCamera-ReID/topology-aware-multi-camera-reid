from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.api import access
from fastapi import HTTPException, Request


def request(path, **headers):
    return Request(
        {
            "type": "http",
            "method": "POST",
            "route": SimpleNamespace(path=path),
            "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
        }
    )


@pytest.fixture(autouse=True)
def installed(monkeypatch):
    monkeypatch.setenv("PERSONREID_ACCESS", "required")
    monkeypatch.setenv("PERSONREID_WORKER_KEY", "worker-only")
    monkeypatch.setenv("PERSONREID_ORIGIN", "http://127.0.0.1:5193")


@pytest.mark.parametrize(
    "path",
    [
        "/v2/processing/claim",
        "/v1/image-worker/poll",
        "/v1/semantic-worker/poll",
    ],
)
def test_worker_endpoints_need_machine_key(path, monkeypatch):
    with pytest.raises(HTTPException) as error:
        access.authorize(request(path, cookie="admin=1"), None)
    assert error.value.status_code == 401
    access.authorize(request(path, authorization="Bearer worker-only"), None)
    monkeypatch.delenv("PERSONREID_WORKER_KEY")
    with pytest.raises(HTTPException):
        access.authorize(request(path, authorization="Bearer worker-only"), None)


def test_worker_cannot_manage_sites(monkeypatch):
    monkeypatch.setattr(access, "current", lambda *args: None)
    with pytest.raises(HTTPException) as error:
        access.authorize(request("/v2/sites", authorization="Bearer worker-only"), None)
    assert error.value.status_code == 401


def test_cross_origin_login_denied():
    with pytest.raises(HTTPException) as error:
        access.authorize(request("/v2/access/login", origin="http://other"), None)
    assert error.value.status_code == 403


def test_first_login_requires_code_and_logs_denial(monkeypatch):
    monkeypatch.setenv("PERSONREID_SETUP_CODE", "right")
    db = Mock()
    db.scalar.side_effect = [0, False]
    body = access.Login(username="test", password="never logged", setup_code="wrong")
    with pytest.raises(HTTPException) as error:
        access.login(body, request("/v2/access/login"), None, db)
    assert error.value.status_code == 403
    assert db.execute.call_args.args[1]["outcome"] == "denied"
    assert "never logged" not in str(db.mock_calls)
    db.commit.assert_called_once()


def test_password_hash_is_salted():
    first = access.password_hash("test password")
    assert first != access.password_hash("test password")
    assert first == access.password_hash("test password", first.split(".")[0])


@pytest.mark.parametrize("allowed", [True, False])
def test_operator_playback_requires_exact_grant(monkeypatch, allowed):
    from uuid import uuid4

    monkeypatch.setattr(
        access, "current", lambda *args: {"username": "watch", "role": "operator"}
    )
    db = Mock()
    db.scalar.return_value = allowed
    req = request("/v2/sites/{site}/archive/{revision}/stream")
    req.scope["method"] = "GET"
    site, revision = uuid4(), uuid4()
    req.scope["path_params"] = {"site": str(site), "revision": str(revision)}
    if allowed:
        access.authorize(req, db)
    else:
        with pytest.raises(HTTPException) as error:
            access.authorize(req, db)
        assert error.value.status_code == 403
        db.commit.assert_called_once()
    assert db.scalar.call_args.args[1] == {
        "site": site,
        "revision": revision,
        "user": "watch",
    }


@pytest.mark.parametrize(
    "path", ["/v2/sites", "/v2/access/operators", "/v2/sites/{site}/archive"]
)
def test_operator_denied_unfiltered_routes(monkeypatch, path):
    monkeypatch.setattr(
        access, "current", lambda *args: {"username": "watch", "role": "operator"}
    )
    db = Mock()
    req = request(path)
    req.scope["method"] = "GET"
    with pytest.raises(HTTPException) as error:
        access.authorize(req, db)
    assert error.value.status_code == 403
    assert db.execute.call_args.args[1]["outcome"] == "denied"


def test_cannot_edit_administrator_as_operator():
    db = Mock()
    db.scalar.return_value = "admin"
    with pytest.raises(HTTPException) as error:
        access.save_operator(
            access.Operator(username="Boss", cameras=[]),
            request("/v2/access/operators"),
            db,
        )
    assert error.value.status_code == 409
    db.commit.assert_not_called()


@pytest.mark.parametrize(
    "role_search,owner_scope,ok",
    [
        (False, "own", False),
        (True, "own", True),
        (True, "unowned", False),
        (True, "revoked", False),
        (True, "empty", False),
    ],
)
@pytest.mark.parametrize(
    "route",
    [
        "/search-plans/{plan}/submit",
        "/search-requests/{request}/results",
        "/search-requests/{request}/results/{media}/image",
        "/work-requests/{request}",
    ],
)
def test_private_search_access(monkeypatch, role_search, owner_scope, ok, route):
    from uuid import uuid4

    actor = {"username": "viewer", "role": "operator", "can_search": role_search}
    monkeypatch.setattr(access, "current", lambda *args: actor)
    path = "/v2/sites/{site}" + route
    req = request(path)
    req.scope["method"] = "POST" if "submit" in route else "GET"
    req.scope["path_params"] = {
        key: str(uuid4())
        for key in ("site", "request", "plan", "media")
        if "{" + key + "}" in path
    }
    cam = uuid4()
    db = Mock()
    db.info = {}
    db.scalars.return_value = [cam]
    db.scalar.return_value = {
        "own": {"camera_ids": [str(cam)]},
        "unowned": None,
        "revoked": {"camera_ids": [str(cam), str(uuid4())]},
        "empty": {"camera_ids": []},
    }[owner_scope]
    if ok:
        access.authorize(req, db)
        assert db.info["operator_cameras"] == {cam}
        assert db.info["operator_name"] == "viewer"
        assert "local_owner=:user" in str(db.scalar.call_args.args[0])
    else:
        with pytest.raises(HTTPException) as error:
            access.authorize(req, db)
        assert error.value.status_code == 403
        assert db.info == {}


def test_restricted_topology():
    edges = [
        {"source_camera_id": "a", "target_camera_id": "b"},
        {"source_camera_id": "b", "target_camera_id": "other"},
    ]
    assert access.visible_edges(edges, {"a", "b"}) == edges[:1]


def test_signout_only_forgets_current_session_photos(monkeypatch):
    from app.api import search_photos

    store = search_photos.PhotoStore()
    monkeypatch.setattr(search_photos, "photos", store)
    for token in ("first", "other"):
        store.attach("site", token + ".shared", None, (1, 1), b"rgb")
    access.forget_photos("first")
    assert list(store.items) == ["other.shared"]


@pytest.mark.parametrize(
    "method,path",
    [
        ("POST", "/v2/sites/{site}/topology"),
        ("PUT", "/v2/sites/{site}/topology/search"),
        ("PUT", "/v2/sites/{site}/cache"),
        ("POST", "/v2/sites/{site}/cache/cleanup"),
        ("POST", "/v2/sites/{site}/cache/camera-reset"),
        ("POST", "/v2/sites/{site}/indexing-schedules"),
        ("GET", "/v2/sites/{site}/search-requests/{request}/journeys"),
        (
            "GET",
            "/v2/sites/{site}/search-requests/{request}/journeys/{journey}/evidence/{media}",
        ),
        ("POST", "/v2/access/operators"),
        ("GET", "/v2/access/events"),
        ("GET", "/v2/sites/{site}/archive-setup/mount"),
        ("GET", "/v2/sites/{site}/archive-setup/folders"),
        ("POST", "/v2/sites/{site}/archive-setup/scan"),
    ],
)
def test_search_access_never_grants_administration_or_exports(
    monkeypatch, method, path
):
    actor = {"username": "viewer", "role": "operator", "can_search": True}
    monkeypatch.setattr(access, "current", lambda *args: actor)
    req = request(path)
    req.scope["method"] = method
    db = Mock()
    with pytest.raises(HTTPException) as error:
        access.authorize(req, db)
    assert error.value.status_code == 403
    assert db.execute.call_args.args[1]["actor"] == "viewer"
    assert db.execute.call_args.args[1]["outcome"] == "denied"
    db.commit.assert_called_once()
