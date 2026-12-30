"""Local M0 restore only. All synthetic timestamps and destinations roll back."""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from app.storage.archive import activate_revision, claim, register_segments
from app.storage.archive_transfer import fingerprint, transfer
from app.storage.database import get_engine
from sqlalchemy import text

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("RUN_ARCHIVE_REPLAY") != "1", reason="Requires reviewed M0 restore"
    ),
]


def test_concurrent_claims():
    engine = get_engine()
    with engine.begin() as conn:
        assert conn.scalar(text("select current_database()")) == "m1_fresh7914"
        site = conn.scalar(
            text(
                """
            INSERT INTO archive_sites(name,timezone) VALUES ('concurrent','UTC')
            RETURNING id
        """
            )
        )
        conn.execute(
            text(
                """
            INSERT INTO archive_sources(site_id,adapter) VALUES (:site,'test')
        """
            ),
            dict(site=site),
        )
        conn.execute(
            text(
                """
            INSERT INTO archive_cameras(site_id,name) VALUES (:site,'fixture')
        """
            ),
            dict(site=site),
        )
        conn.execute(
            text(
                """
            INSERT INTO archive_channel_bindings
                (site_id,source_id,channel,camera_id,active)
            SELECT s.site_id,s.id,'1',c.id,'[2026-01-01,)' FROM archive_sources s
            JOIN archive_cameras c USING(site_id) WHERE s.site_id=:site
        """
            ),
            dict(site=site),
        )
        conn.execute(
            text(
                """
            INSERT INTO archive_recordings(site_id,source_id,external_key)
            SELECT site_id,id,'test' FROM archive_sources WHERE site_id=:site
        """
            ),
            dict(site=site),
        )
        rev = conn.scalar(
            text(
                """
            INSERT INTO archive_recording_revisions(site_id,source_id,recording_id,
                binding_id,fingerprint,time_base_num,time_base_den,clock_revision,
                starts_at,ends_at)
            SELECT r.site_id,r.source_id,r.id,b.id,'fixture',1,1,'v1',
                   '2026-01-02 10:00Z','2026-01-02 10:05Z'
            FROM archive_recordings r JOIN archive_channel_bindings b USING(source_id)
            WHERE r.site_id=:site RETURNING id
        """
            ),
            dict(site=site),
        )
        activate_revision(conn, site, rev)
        register_segments(conn, site, rev)
        segment = conn.scalar(
            text("select id from archive_segments where site_id=:s"), dict(s=site)
        )
    barrier = Barrier(2)

    def race():
        with engine.begin() as conn:
            barrier.wait(timeout=5)
            return claim(conn, site, segment, "test", "v1")

    try:
        with ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(race) for _ in range(2)]
            assert sum(job.result() is not None for job in futures) == 1
    finally:
        with engine.begin() as conn:
            for table in (
                "attempts",
                "feature_work",
                "segment_inputs",
                "segments",
                "revision_status",
                "recording_revisions",
                "recordings",
                "channel_bindings",
                "cameras",
                "sources",
            ):
                conn.execute(
                    text(f"DELETE FROM archive_{table} WHERE site_id=:s"), dict(s=site)
                )
            conn.execute(text("DELETE FROM archive_sites WHERE id=:s"), dict(s=site))


def test_eight_synthetic_clocks():
    engine = get_engine()
    with engine.connect() as c:
        assert c.scalar(text("select current_database()")) == "m1_copy7914"
        c.exec_driver_sql(Path("tests/integration/archive_registry.sql").read_text())
        site = c.execute(
            text(
                """
            select distinct site_id from archive_legacy_links
            where origin='scout7' and mapping_version='1'
        """
            )
        ).scalar_one()
        src = c.scalar(
            text(
                """insert into archive_sources(site_id,adapter) values (:site,
                    'synthetic') returning id"""
            ),
            dict(site=site),
        )
        run = c.scalar(text("select id from runs where id like '55ae%'"))
        for camera in range(8):
            p = dict(site=site, src=src, cam=str(camera), run=run)

            def one(sql, p=p):
                return c.execute(text(sql), p).scalar_one()

            p["camera"] = one(
                """insert into archive_cameras(site_id,name) values (:site,:cam)
                    returning id"""
            )
            p["binding"] = one(
                """insert into archive_channel_bindings(site_id,source_id,channel,
                    camera_id,active) values (:site,:src,:cam,:camera,
                    '[2026-01-01,)') returning id"""
            )
            p["rec"] = one(
                """insert into archive_recordings(site_id,source_id,external_key)
                    values (:site,:src,:cam) returning id"""
            )
            rev = one(
                """insert into archive_recording_revisions(site_id,source_id,
                    recording_id,binding_id,fingerprint,time_base_num,time_base_den,
                    clock_revision,starts_at,ends_at) values (:site,:src,:rec,
                    :binding,:cam,1,1000000,'synthetic','2026-01-02 10:00Z',
                    '2026-01-02 10:04Z') returning id"""
            )
            activate_revision(c, site, rev)
            mapping = dict(
                revision=str(rev),
                source_zero_us=780000000,
                fingerprint=str(camera),
                clock_revision="synthetic",
                source_digest=fingerprint(
                    one(
                        """select payload from sources join run_videos v on
                            v.source_id=sources.id where run_id=:run and
                            v.camera=cast(:cam as int)"""
                    )
                ),
                appearance=one("select model_id from runs where id=:run"),
                encoder_digest=fingerprint(
                    one(
                        "select m.payload from model_versions m join runs r "
                        "on m.id=r.model_id where r.id=:run"
                    )
                ),
                semantic=one(
                    "select distinct model from semantic_crops where run_id=:run"
                ),
                pipeline="synthetic",
                media_verified=True,
            )

            def go(camera=camera, mapping=mapping):
                return transfer(
                    c, site, "scout7", "1", run + "/" + str(camera), mapping
                )

            if camera == 0:
                with pytest.raises(ValueError, match="Unverified"):
                    go(mapping=dict(mapping, media_verified=False))
                with pytest.raises(ValueError, match="Unverified"):
                    go(mapping=dict(mapping, appearance="wrong-model"))
                save = c.begin_nested()
                assert go() > 0
                save.rollback()
            assert go() > 0
            assert go() == 0

        assert (
            one(
                """select count(*) from archive_appearance_vectors v
            join archive_tracks t on t.id=v.owner_id
            join vectors s on s.run_id=:run and s.track=t.local_key
            where v.embedding=s.embedding"""
            )
            == 1308
        )
        for table, expected in [
            ("tracks", 1939),
            ("observations", 161273),
            ("media", 3660),
            ("appearance_vectors", 1308),
            ("semantic_vectors", 3660),
        ]:
            assert one("select count(*) from archive_" + table) == expected
        assert (
            one(
                """select count(*) from archive_observations a join archive_tracks t
                    on t.id=a.track_id
            join observations o on o.track=t.local_key and o.frame=a.frame where
                o.run_id=:run
            and a.evidence=o.payload and a.offset_us=o.timestamp_us-780000000"""
            )
            == 161273
        )
        assert (
            one(
                """select count(*) from archive_semantic_vectors v join archive_media
                    m on v.owner_id=m.id
            join archive_observations o on o.id=m.observation_id join archive_tracks
                t on t.id=o.track_id
            join semantic_crops s on s.run_id=:run and s.track=t.local_key and
                s.frame=o.frame
            where v.embedding=s.embedding"""
            )
            == 3660
        )
        assert (
            one("select count(*) from archive_feature_work where state='complete'") == 0
        )
