import httpx
import pytest
from app.api.client import APIError, Client
from app.api.contracts import Registration, Search
from pydantic import ValidationError


@pytest.mark.parametrize(
    "request_data",
    [
        dict(mode="scout", sources=[dict(camera=1)], start=7799, end=7801),
        dict(mode="scout", sources=[dict(camera=1)] * 2, start=7800, end=7801),
        dict(mode="video", sources=[dict(camera=2, file="../a.mp4")], start=0, end=5),
        dict(mode="video", sources=[dict(camera=2, file="a.mp4")], start=5, end=5),
        dict(mode="saved", sources=[dict(camera=1)], start=7800, end=9600),
    ],
)
def test_registration_validation(request_data):
    with pytest.raises(ValidationError):
        Registration(**request_data)


@pytest.mark.parametrize(
    "values",
    [
        dict(vector=[1.0] * 1279),
        dict(vector=[0.0] * 1280),
        dict(track="a", exclude=[1, 1]),
        dict(track="a", vector=[1.0] * 1280),
        dict(vector=[float("nan")] * 1280),
    ],
)
def test_query_validation(values):
    with pytest.raises(ValidationError):
        Search(model_id="x", **values)


def test_client_retries_and_validation(monkeypatch):
    monkeypatch.setattr("app.api.client.time.sleep", lambda _: None)
    calls = []

    def respond(req):
        calls.append(req.url.path)
        if len(calls) == 1:
            raise httpx.ReadTimeout("interrupted")
        if len(calls) == 2:
            return httpx.Response(503)
        return httpx.Response(200, json=[] if len(calls) == 3 else [{"bad": 1}])

    with Client("http://test", transport=httpx.MockTransport(respond)) as api:
        assert api.jobs() == []
        assert calls == ["/v1/runs"] * 3
        with pytest.raises(APIError, match="Unexpected"):
            api.jobs()
