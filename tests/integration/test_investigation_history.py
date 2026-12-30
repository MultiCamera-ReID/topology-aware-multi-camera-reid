"""Exercise History SQL and stale edits on a disposable PostgreSQL database."""

import json
import os
from datetime import date
from uuid import uuid4

import pytest
from app.api.archive_review import InvestigationMetadata, history, update_investigation
from app.storage.database import get_engine
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_INTEGRATION") != "1", reason="Disposable DB"),
]


def test_history_filtering_and_shared_metadata():
    site, other_site, camera = [uuid4() for _ in range(3)]
    with get_engine().begin() as conn:
        for table in (
            "archive_sites",
            "archive_processing_plans",
            "archive_processing_requests",
            "archive_journeys",
            "archive_investigation_metadata",
            "archive_feature_work",
            "archive_request_work",
        ):
            conn.exec_driver_sql(
                f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING CONSTRAINTS "
                "INCLUDING DEFAULTS INCLUDING INDEXES) ON COMMIT DROP"
            )
        conn.exec_driver_sql("SET LOCAL search_path TO pg_temp,pg_catalog")
        db = Session(bind=conn, join_transaction_mode="create_savepoint")
        db.execute(
            text("""
            INSERT INTO archive_sites(id,name,timezone)
            VALUES (:site,'First test site','Asia/Kolkata'),
                   (:other,'Other test site','UTC')
        """),
            {"site": site, "other": other_site},
        )

        def seed(owner, instant, mode="text", prompt="Same jacket", count=None):
            plan, request = uuid4(), uuid4()
            scope = {
                "camera_ids": [str(camera)],
                "starts_at": "2026-12-24T18:00:00Z",
                "ends_at": "2026-12-24T19:00:00Z",
            }
            parsed = (
                {"input_mode": mode, "photo_revision": "temporary"}
                if mode == "image"
                else {}
            )
            db.execute(
                text("""
                INSERT INTO archive_processing_plans(id,site_id,scope,expires_at,
                    original_prompt,interpretation)
                VALUES (:plan,:site,CAST(:scope AS jsonb),now()+interval '1 hour',
                    :prompt,CAST(:parsed AS jsonb))
            """),
                dict(
                    plan=plan,
                    site=owner,
                    scope=json.dumps(scope),
                    prompt=prompt,
                    parsed=json.dumps(parsed),
                ),
            )
            db.execute(
                text("""
                INSERT INTO archive_processing_requests(
                    id,site_id,plan_id,idempotency_key,state,created_at,
                    result_refs,review_expires_at
                ) VALUES (:id,:site,:plan,:key,'completed',
                    CAST(:instant AS timestamptz),
                    CAST(:matches AS jsonb),now()+interval '1 hour')
            """),
                dict(
                    id=request,
                    site=owner,
                    plan=plan,
                    key=str(request),
                    instant=instant,
                    matches=json.dumps([{}] * count) if count is not None else None,
                ),
            )
            return request

        photo = seed(site, "2026-12-24T18:35:00Z", "image", None, 0)
        a = seed(site, "2026-12-24T18:10:00Z")
        b = seed(site, "2026-12-24T18:10:00Z")
        seed(other_site, "2026-12-24T18:40:00Z", prompt="Private other site")
        for index in range(26):
            seed(site, "2026-12-24T16:10:00Z", prompt=f"Earlier {index}")

        def rows(**filters):
            return list(
                history(
                    site, db, **({"offset": 0, "limit": 25, "keyword": ""} | filters)
                )
            )

        assert [row["id"] for row in rows(limit=2, offset=1)] == sorted(
            [a, b], reverse=True
        )
        assert len(rows(offset=25)) == 4
        assert len(rows(submitted_to=date(2026, 12, 24), offset=25)) == 3
        assert (
            rows(submitted_from=date(2026, 12, 25), camera=camera, mode="image")[0][
                "id"
            ]
            == photo
        )
        assert rows(mode="image")[0]["match_count"] == 0
        assert rows(keyword="same JACKET")[0]["match_count"] is None
        assert rows(keyword="Private other site") == []
        assert rows(journeys=True) == []
        first = update_investigation(
            site,
            a,
            InvestigationMetadata(name="  North gate review  ", pinned=True, version=0),
            db,
        )
        assert first == {"name": "North gate review", "pinned": True, "version": 1}
        for owner, version, code in [(site, 0, 409), (other_site, 1, 404)]:
            with pytest.raises(HTTPException) as error:
                update_investigation(
                    owner, a, InvestigationMetadata(pinned=False, version=version), db
                )
            assert error.value.status_code == code
        row = rows(pinned=True, keyword="north", status="finished")[0]
        assert row["id"] == a and row["prompt"] == "Same jacket" and row["version"] == 1
        cleared = update_investigation(
            site, a, InvestigationMetadata(pinned=False, version=1), db
        )
        assert cleared["name"] is None and cleared["version"] == 2
        assert rows(pinned=True) == []
        db.close()
