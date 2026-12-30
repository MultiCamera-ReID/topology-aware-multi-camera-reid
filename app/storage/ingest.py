"""Import immutable worker outputs in the caller's transaction."""

import gzip
import json
from pathlib import Path

import numpy as np
from pgvector import Vector
from psycopg.types.json import Jsonb
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.pipeline.reuse import check_parent, crop_digest
from app.pipeline.verify import lines, verify
from app.reid.registry import fingerprint, resolve
from app.storage import legacy_run_schema as db
from app.topology.geometry import digest
from app.topology.versions import CALIBRATED, MANUAL, check_run, decode, version


def read(path):
    return json.loads(path.read_bytes())


def paths(job):
    if job.payload["mode"] == "saved":
        return (
            Path("artifacts/runs/phase51_full"),
            Path("artifacts/phase6"),
            Path("artifacts/phase6/automatic"),
            Path("artifacts/scout/topology/graph.json"),
        )
    root = Path("artifacts/jobs") / job.id

    def folder(name):
        return root / str(job.checkpoint[name]) / name

    return (
        folder("tracking") / job.id,
        folder("association"),
        folder("evaluation"),
        folder("association") / "graph.json",
    )


def ensure(session, table, key, payload):
    session.execute(
        insert(table).values(id=key, payload=payload).on_conflict_do_nothing()
    )
    if session.scalar(select(table.c.payload).where(table.c.id == key)) != payload:
        raise ValueError("Conflicting version")


def ingest(session, job):
    run, folder, evaluation, graph_path = paths(job)
    manifest = read(run / "manifest.json")
    args = manifest["args"]
    req = job.payload
    expected = "phase51_full" if req["mode"] == "saved" else job.id
    if req.get("parent_id"):
        parent = session.execute(
            select(db.runs).where(db.runs.c.id == req["parent_id"])
        ).one()
        expected = "phase51_full" if parent.payload["mode"] == "saved" else parent.id
        t = db.evaluations.c
        original = session.scalar(
            select(t.payload).where(t.run_id == parent.id, t.kind == "verification")
        )

    if (
        args["run_id"] != expected
        or args["dataset"] != ("video" if req["mode"] == "video" else "scout")
        or args["sequence"] != 1
        or args["cameras"] != [s["camera"] for s in req["sources"]]
        or (args["start_frame"], args["end_frame"]) != (req["start"], req["end"])
    ):
        raise ValueError("Registration mismatch")
    if req["mode"] == "video":
        for source in req["sources"]:
            src = manifest["inputs"][str(source["camera"])]
            if (
                Path(src["path"].replace(chr(92), "/")).name != source["file"]
                or src["offset_us"] != source["offset_us"]
                or src.get("frames") != source.get("frames")
                or src.get("sha256") != source.get("sha256")
            ):
                raise ValueError("Video mismatch")
    checked = verify(run)
    stats = read(folder / "association.json")
    checked["crops_sha256"] = crop_digest(run)
    if req.get("parent_id"):
        check_parent(paths(parent)[0], run, original["hashes"], parent.id)
        prior = read(paths(parent)[1] / "association.json")
        if original.get("crops_sha256", checked["crops_sha256"]) != checked[
            "crops_sha256"
        ] or any(stats[k] != prior[k] for k in ("floor", "margin", "graph_sha256")):
            raise ValueError("Comparison inputs changed")
    audit = read(folder / "verification.json")
    graph = read(graph_path)
    topology = decode(graph)
    check_run(topology, manifest, checked["hashes"], formal=stats.get("formal", False))
    if not req.get("graph_id") and (
        version(topology) in (CALIBRATED, MANUAL)
        or topology.graph.get("purpose") == "development"
    ):
        raise ValueError("External graph must be pinned at registration")
    if req.get("graph_id") and req["graph_id"] != stats["graph"]:
        raise ValueError("Pinned graph mismatch")
    if (
        checked["hashes"] != stats["inputs"]
        or stats["graph_sha256"] != digest(graph_path)
        or stats["graph"] != graph["graph"]["id"]
        or manifest["encoder"] != resolve(req.get("encoder_id"))
        or (req.get("parent_id") and stats["graph"] != parent.graph_id)
        or any(clock["reversed"] for clock in checked["clock"].values())
    ):
        raise ValueError("Unverified inputs, timestamps or model")
    rid = job.id
    model = fingerprint(manifest["encoder"])
    ensure(session, db.models, model, manifest["encoder"])
    ensure(session, db.graphs, stats["graph"], graph)
    session.execute(
        update(db.runs)
        .where(db.runs.c.id == rid)
        .values(model_id=model, graph_id=stats["graph"])
    )
    members = read(folder / "memberships.json")["combined"]
    conn = session.connection().connection.driver_connection

    def copy(table, rows):
        with (
            conn.cursor() as cursor,
            cursor.copy("COPY " + table + " FROM STDIN") as stream,
        ):
            for row in rows:
                stream.write_row((rid, *row))

    def journeys():
        seen = set()
        for j in lines(folder / "journeys.jsonl"):
            if not j["timeline"] or len(j["links"]) != len(j["timeline"]) - 1:
                raise ValueError("Missing journey evidence")
            order = [(t["start"] is None, t["start"], t["key"]) for t in j["timeline"]]
            if order != sorted(order) or any(
                t["start"] is not None and t["start"] > t["end"] for t in j["timeline"]
            ):
                raise ValueError("Out of order journey")
            samples = [
                (c["timestamp_us"] is None, c["timestamp_us"], c["key"], c["frame"])
                for c in j["crops"]
            ]
            if samples != sorted(samples) or any(
                members[c["key"]] != j["identity"] for c in j["crops"]
            ):
                raise ValueError("Invalid crop timeline")
            for entry in j["timeline"]:
                key = entry["key"]
                if key in seen or members[key] != j["identity"]:
                    raise ValueError("Invalid journey")
                seen.add(key)
            yield j["identity"], Jsonb(j)
        if seen != set(members) or len(seen) != checked["tracks"]:
            raise ValueError("Incomplete identity coverage")

    copy("identities", journeys())

    def track_rows():
        for t in lines(run / "tracklets.jsonl"):
            obs = t["observations"]
            yield (
                t["key"],
                t["camera"],
                obs[0]["timestamp_us"],
                obs[-1]["timestamp_us"],
                members[t["key"]],
                t["exclusion"],
            )

    copy("tracklets", track_rows())
    copy(
        "observations",
        (
            (t["key"], o["frame"], o["timestamp_us"], Jsonb(o))
            for t in lines(run / "tracklets.jsonl")
            for o in t["observations"]
        ),
    )
    with np.load(run / "descriptors.npz", allow_pickle=False) as data:
        copy(
            "vectors",
            (
                (k, model, Vector(v).to_text())
                for k, v in zip(data["keys"].tolist(), data["vectors"], strict=True)
            ),
        )
    accepted = []

    def decisions():
        count = 0
        with gzip.open(folder / "decisions.jsonl.gz", "rt") as stream:
            for line in stream:
                row = json.loads(line)
                a, b = row["a"], row["b"]
                if row["graph"] != stats["graph"]:
                    raise ValueError("Changed graph")
                if row["variants"]["combined"][2] == "accepted":
                    if members[a] != members[b]:
                        raise ValueError("Invalid identity link")
                    accepted.append((a, b, members[a]))
                count += 1
                yield a, b, line.strip()
        if count != audit["candidates"] or len(accepted) != len(members) - len(
            set(members.values())
        ):
            raise ValueError("Incomplete decision archive")

    copy("decisions", decisions())
    copy("identity_links", accepted)
    summary = {"verification": checked, "association": stats["actions"], "audit": audit}
    if req["mode"] != "video":
        report = read(evaluation / "report.json")
        tracking = read(run / "evaluation.json")
        if (
            tracking["run"] != expected
            or {str(k): v for k, v in report["labels"].items()}
            != tracking["label_hashes"]
        ):
            raise ValueError("Evaluation mismatch")
        if (
            req.get("parent_id")
            and tracking["label_hashes"]
            != read(paths(parent)[0] / "evaluation.json")["label_hashes"]
        ):
            raise ValueError("Changed annotation set")
        summary.update(tracking=tracking["macro"], identity=report["metrics"])
    copy("evaluations", ((k, Jsonb(v)) for k, v in summary.items()))
