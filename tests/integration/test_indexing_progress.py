"""Exercise the production PostgreSQL coverage query with session-local fixtures."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.api.indexing import _features, searchable_coverage
from app.storage.database import get_engine

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_INTEGRATION") != "1", reason="Disposable DB"),
]


def test_progress_counts_unique_intervals_and_requires_all_stages():
    site, first, second, source = [uuid4() for _ in range(4)]
    features = _features()
    with get_engine().connect() as db:
        # Only temporary tables are visible to the fixture. A missing relation
        # must fail instead of falling back to the installed site's tables.
        db.exec_driver_sql("SET LOCAL search_path TO pg_temp,pg_catalog")
        db.exec_driver_sql("""
            CREATE TEMP TABLE archive_sites(
                id uuid, site_kind varchar(16) NOT NULL DEFAULT 'standard'
            );
            CREATE TEMP TABLE archive_cameras(site_id uuid,id uuid,name text);
            CREATE TEMP TABLE archive_sources(id uuid,site_id uuid,adapter text,settings jsonb);
            CREATE TEMP TABLE archive_channel_bindings(
                id uuid,site_id uuid,camera_id uuid,source_id uuid,active tstzrange);
            CREATE TEMP TABLE archive_recording_revisions(
                id uuid,binding_id uuid,source_id uuid,ends_at timestamptz);
            CREATE TEMP TABLE archive_revision_status(
                revision_id uuid,current_revision boolean,available boolean);
            CREATE TEMP TABLE archive_segments(
                site_id uuid,id uuid,revision_id uuid,version text,
                starts_at timestamptz,ends_at timestamptz);
            CREATE TEMP TABLE archive_cache_policies(site_id uuid,rolling_days int);
            CREATE TEMP TABLE archive_feature_work(
                id uuid,site_id uuid,segment_id uuid,stage text,state text,fingerprint text);
            CREATE TEMP TABLE archive_work_dependencies(
                site_id uuid,work_id uuid,prerequisite_work_id uuid);
            CREATE TEMP TABLE archive_discovery_settings(source_id uuid,summary jsonb);
            CREATE TEMP TABLE archive_index_camera_pauses(site_id uuid,camera_id uuid);
            CREATE TEMP TABLE archive_index_resets(site_id uuid,camera_id uuid,held boolean);
        """)
        db.execute(text("INSERT INTO archive_sites(id) VALUES(:site)"), {"site": site})
        db.execute(text("INSERT INTO archive_sources VALUES(:source,:site,'local-folder','{}')"),
                   {"source": source, "site": site})
        for name, camera in [("A", first), ("B", second)]:
            params = dict(site=site, source=source, camera=camera, name=name)
            db.execute(text("INSERT INTO archive_cameras VALUES(:site,:camera,:name)"), params)
            db.execute(text("INSERT INTO archive_channel_bindings VALUES(:camera,:site,:camera,:source,'(,)')"), params)
            db.execute(text("INSERT INTO archive_recording_revisions VALUES(:camera,:camera,:source,now())"), params)
            db.execute(text("INSERT INTO archive_revision_status VALUES(:camera,true,true)"), params)
            for low, high in [(0, 60), (20, 50), (60, 100)]:
                segment, tracking = uuid4(), uuid4()
                db.execute(text("""
                    INSERT INTO archive_segments VALUES(:site,:segment,:camera,'utc5-v1',
                        now()-interval '100 seconds'+:low*interval '1 second',
                        now()-interval '100 seconds'+:high*interval '1 second')
                """), dict(params, segment=segment, low=low, high=high))
                for stage, fingerprint in features.items():
                    work = tracking if stage == "tracking" else uuid4()
                    state = "complete" if camera == first and high <= 60 else "pending"
                    if stage != "semantic":
                        state = "complete"
                    db.execute(text("""
                        INSERT INTO archive_feature_work VALUES(
                            :work,:site,:segment,:stage,:state,:fingerprint)
                    """), dict(site=site, work=work, segment=segment, stage=stage,
                               state=state, fingerprint=fingerprint))
                    if work != tracking:
                        db.execute(text("""
                            INSERT INTO archive_work_dependencies VALUES(:site,:work,:tracking)
                        """), dict(site=site, work=work, tracking=tracking))

        for paused in (False, True):
            if paused:
                db.execute(text("INSERT INTO archive_index_camera_pauses VALUES(:site,:camera)"),
                           dict(site=site, camera=second))
            a, b = searchable_coverage(site, db)["cameras"]
            assert b["paused"] == paused
            assert a["eligible_seconds"] == b["eligible_seconds"] == 100
            assert a["searchable_seconds"] == 60 and b["searchable_seconds"] == 0
            assert a["gap_seconds"] == b["gap_seconds"] == 0
