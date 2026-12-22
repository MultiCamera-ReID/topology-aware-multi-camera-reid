"""HTTP-only client shared by native execution and Streamlit."""

import time
from uuid import UUID

import httpx
from pydantic import TypeAdapter, ValidationError

from app.api.contracts import History, Hit, Job, Registration, Search


class APIError(RuntimeError):
    pass


class Client:
    def __init__(self, url, transport=None):
        self.http = httpx.Client(
            base_url=url.rstrip("/") + "/v1/",
            timeout=15,
            transport=transport,
            trust_env=False,
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self.http.close()

    def request(self, kind, path, body=None, key=None):
        for attempt in range(3):
            try:
                response = self.http.request(
                    "POST" if body is not None else "GET",
                    path,
                    json=body,
                    headers={"Idempotency-Key": key} if key else {},
                    timeout=1800 if path.endswith("/ingest") else 15,
                )
                if response.status_code in (502, 503, 504) and attempt < 2:
                    time.sleep(0.2 * (attempt + 1))
                    continue
                if not response.is_success:
                    raise APIError(f"HTTP {response.status_code} {response.text[:250]}")
                if kind is bytes:
                    return response.content
                return TypeAdapter(kind).validate_json(response.content)
            except httpx.TransportError as exc:
                if attempt == 2:
                    raise APIError("API connection failed") from exc
                time.sleep(0.2 * (attempt + 1))
            except ValidationError as exc:
                raise APIError("Unexpected API response") from exc

    def register(self, request: Registration, key: str) -> Job:
        return self.request(Job, "runs", request.model_dump(), key)

    def jobs(self, offset=0) -> list[Job]:
        return self.request(list[Job], f"runs?offset={offset}")

    def status(self, rid) -> Job:
        return self.request(Job, f"runs/{UUID(str(rid))}")

    def update(self, rid, action, token, **values) -> Job:
        return self.request(
            Job, f"runs/{UUID(str(rid))}/{action}", dict(token=str(token), **values)
        )

    def search(self, rid, query: Search) -> list[Hit]:
        return self.request(list[Hit], f"runs/{rid}/search", query.model_dump())

    def history(self, rid, identity) -> History:
        return self.request(History, f"runs/{rid}/identities/{identity}")

    def crop(self, rid, track, frame) -> bytes:
        return self.request(bytes, f"runs/{rid}/crops/{track}/{frame}")
