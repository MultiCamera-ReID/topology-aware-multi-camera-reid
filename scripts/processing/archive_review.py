"""Reconcile legacy evidence on an isolated restore with explicit clock mappings."""

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from app.core.config import load_settings
from app.storage.archive_transfer import transfer
from sqlalchemy import create_engine, text

# PostgreSQL hashes source rows locally so media and vector values stay in the DB.
ENTITIES = {
    "channel": ("run_videos", "camera"),
    "track": ("tracklets", "key"),
    "observation": ("observations", "track,frame"),
    "appearance": ("vectors", "track"),
    "semantic": ("semantic_crops", "model,track,frame"),
}


def review(engine, origin, target, site, batch, manifest, apply=False):
    if not target.startswith("m1_") or target == origin:
        raise ValueError("Expected distinct m1_ rehearsal database")
    mapping = json.dumps(manifest, sort_keys=True)
    digest = sha256(mapping.encode()).hexdigest()
    params = dict(
        site=site,
        batch=batch,
        origin=origin,
        digest=digest,
        mapping=mapping,
        version=manifest["version"],
    )
    counts = Counter()
    with engine.begin() as conn:
        conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
        if conn.scalar(text("SELECT current_database()")) != target:
            raise ValueError("Unexpected target")
        prior = conn.execute(
            text(
                """
            SELECT site_id, origin, manifest_digest FROM archive_import_batches WHERE
                id=:batch
        """
            ),
            params,
        ).one_or_none()
        if prior and tuple(prior) != (site, origin, digest):
            raise ValueError("Batch manifest changed")
        if apply:
            conn.execute(
                text(
                    """
                INSERT INTO archive_import_batches(id,site_id,origin,manifest_digest)
                VALUES (:batch,:site,:origin,:digest) ON CONFLICT DO NOTHING
            """
                ),
                params,
            )
            if not conn.scalar(
                text(
                    """
                SELECT true FROM archive_import_batches WHERE id=:batch AND
                    site_id=:site
                AND origin=:origin AND manifest_digest=:digest
            """
                ),
                params,
            ):
                raise ValueError("Batch manifest changed")
        for kind, (table, columns) in ENTITIES.items():
            params["kind"] = kind
            camera = "s.camera" if kind in ("channel", "track") else "t.camera"
            join = (
                ""
                if camera == "s.camera"
                else ("JOIN tracklets t ON t.run_id=s.run_id AND t.key=s.track")
            )
            keys = ",".join("s." + key for key in columns.split(","))
            rows = f"""
                SELECT s.run_id, jsonb_build_array({keys})::text AS local_key,
                       encode(sha256(convert_to(to_jsonb(s)::text,'UTF8')),'hex') AS
                           digest,
                       CASE WHEN CAST(:mapping AS jsonb)->'channels' ? (s.run_id ||
                           '/' || {camera})
                            THEN 'needs_verified_provenance' ELSE 'unmapped_channel'
                                END AS reason
                FROM {table} s {join}
            """
            result = conn.execute(
                text(
                    f"""
                WITH input AS ({rows})
                SELECT i.reason,count(*),count(l.id),
                       count(*) FILTER (WHERE l.digest <> i.digest OR
                           b.manifest_digest <> :digest OR
                           (l.reason <> i.reason AND l.reason <> 'mapped'))
                FROM input i LEFT JOIN archive_legacy_links l
                ON l.site_id=:site AND l.origin=:origin AND l.run_id=i.run_id
                AND l.kind=:kind AND l.local_key=i.local_key AND
                    l.mapping_version=:version
                LEFT JOIN archive_import_batches b ON b.id=l.batch_id
                GROUP BY i.reason
            """
                ),
                params,
            )
            for reason, total, existing, conflicts in result:
                counts[kind] += total
                counts[reason] += total
                counts["existing"] += existing
                counts["conflicts"] += conflicts
            if apply:
                if counts["conflicts"]:
                    raise ValueError("Conflicting legacy records")
                result = conn.execute(
                    text(
                        f"""
                    INSERT INTO archive_legacy_links
                    (site_id,batch_id,origin,run_id,kind,local_key,mapping_version,
                        digest,reason)
                    SELECT :site,:batch,:origin,run_id,:kind,local_key,:version,
                        digest,reason
                    FROM ({rows}) input ON CONFLICT DO NOTHING
                """
                    ),
                    params,
                )
                counts["inserted"] += result.rowcount
        if apply and counts["inserted"] + counts["existing"] != sum(
            counts[kind] for kind in ENTITIES
        ):
            raise ValueError("Reconciliation failed")
    for channel, mapping in sorted(manifest["channels"].items()):
        if not isinstance(mapping, dict) or mapping.get("approved") is not True:
            counts["pending_review"] += 1
            continue
        with engine.begin() as conn:
            if conn.scalar(text("SELECT current_database()")) != target:
                raise ValueError("Unexpected target")
            if apply:
                counts["transferred"] += transfer(
                    conn, site, origin, manifest["version"], channel, mapping
                )
            else:
                counts["proposed_channels"] += 1
    return dict(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--site", required=True, type=UUID)
    parser.add_argument("--batch", required=True, type=UUID)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    args = vars(parser.parse_args())
    args["manifest"] = json.loads(args["manifest"].read_text(encoding="utf-8"))
    print(json.dumps(review(create_engine(load_settings().database_url), **args)))
