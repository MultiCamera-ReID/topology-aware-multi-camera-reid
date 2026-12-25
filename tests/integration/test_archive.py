"""Run against a migrated disposable M1 database."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from app.storage.archive import (
    activate_revision,
    buckets,
    claim,
    complete,
    gaps,
    register_segments,
)
from app.storage.database import get_engine
from sqlalchemy import text

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("RUN_DB_INTEGRATION") != "1", reason="Disposable database required"
    ),
]


def test_registry_and_coverage():
    with get_engine().connect() as conn:
        assert conn.scalar(text("SELECT current_database()")).startswith("m1_")
        conn.exec_driver_sql(
            Path(__file__).with_name("archive_registry.sql").read_text()
        )
        site, source, binding = conn.execute(
            text(
                """
            SELECT site_id,source_id,id FROM archive_channel_bindings
            WHERE channel='32' AND active @> '2026-01-02'::timestamptz LIMIT 1
        """
            )
        ).one()
        start = datetime(2026, 1, 2, 10, 12, tzinfo=UTC)
        end = start + timedelta(minutes=25)
        assert len(list(buckets(start, end))) == 6
        args = dict(site=site, source=source, binding=binding, start=start, end=end)
        args["recording"] = conn.scalar(
            text(
                """
            INSERT INTO archive_recordings(site_id,source_id,external_key)
            VALUES (:site,:source,'file') RETURNING id
        """
            ),
            args,
        )
        revision = conn.scalar(
            text(
                """
            INSERT INTO archive_recording_revisions(site_id,recording_id,binding_id,
                source_id,fingerprint,time_base_num,time_base_den,clock_revision,
                    starts_at,ends_at)
            VALUES (:site,:recording,:binding,:source,'sha',1,1000,'v1',:start,:end)
            RETURNING id
        """
            ),
            args,
        )
        activate_revision(conn, site, revision)
        for _ in range(2):
            register_segments(conn, site, revision)
        segments = conn.scalars(
            text(
                """
            SELECT id FROM archive_segments WHERE revision_id=:rev ORDER BY starts_at
        """
            ),
            dict(rev=revision),
        ).all()
        assert len(segments) == 6
        scope = (site, revision, "tracking", "cfg", start, end)
        assert gaps(conn, *scope) == [(start, end)]
        for segment in segments:
            key = (site, segment, "tracking", "cfg")
            lease = claim(conn, *key)
            if segment == segments[0]:
                # A second session cannot publish the uncommitted attempt.
                with get_engine().connect() as other:
                    with pytest.raises(ValueError, match="superseded"):
                        complete(other, site, *lease, lambda _: 0)
            assert claim(conn, *key) is None
            if segment == segments[0]:
                conn.execute(
                    text(
                        """
                    UPDATE archive_feature_work SET expires=now()-interval '1 second'
                    WHERE id=:work
                """
                    ),
                    {"work": lease.work_id},
                )
                retry = claim(conn, *key)
                with pytest.raises(ValueError, match="superseded"):
                    complete(conn, site, *lease, lambda _: 0)
                lease = retry
                with pytest.raises(ValueError, match="output count"):
                    complete(conn, site, *lease, lambda _: -1)
            complete(conn, site, *lease, lambda _: 0)
            assert claim(conn, *key) is None
        assert gaps(conn, *scope) == []
        assert gaps(conn, *scope[:4], start, end + timedelta(minutes=1)) == [
            (end, end + timedelta(minutes=1))
        ]
        assert gaps(conn, site, revision, "tracking", "cfg2", start, end) == [
            (start, end)
        ]
        assert gaps(conn, site, revision, "semantic", "cfg", start, end) == [
            (start, end)
        ]
        conn.execute(
            text(
                """
            UPDATE archive_feature_work SET state='evicted',output_count=NULL
            WHERE segment_id=:segment
        """
            ),
            {"segment": segments[1]},
        )
        assert gaps(conn, *scope) == [
            (start + timedelta(minutes=3), start + timedelta(minutes=8))
        ]
        conn.execute(
            text(
                """
            UPDATE archive_revision_status SET available=false WHERE revision_id=:rev
        """
            ),
            dict(rev=revision),
        )
        assert claim(conn, site, segments[1], "tracking", "cfg") is None
        assert len(gaps(conn, *scope)) == 1
        replacement = conn.scalar(
            text(
                """
            INSERT INTO archive_recording_revisions(site_id,recording_id,binding_id,
                source_id,fingerprint,time_base_num,time_base_den,clock_revision,
                    starts_at,ends_at)
            VALUES (:site,:recording,:binding,:source,'replacement',1,1000,'v1',
                :start,:end)
            RETURNING id
        """
            ),
            args,
        )
        activate_revision(conn, site, replacement)
        assert gaps(conn, *scope) == [(start, end)]
