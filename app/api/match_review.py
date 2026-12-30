"""Re-rank every recorded cross-camera candidate before paging."""

from time import perf_counter
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.maps import result, revision
from app.api.runs import Limit, Offset, SessionDep, fetch, topology
from app.association.resolve import MARGIN, MIN_SCORE, VARIANTS, link_barrier
from app.storage import legacy_run_schema as db
from app.topology.revisions import Hash, overlay
from app.topology.scoring import View, score
from app.topology.versions import decode

router = APIRouter(prefix="/v1")


def compare(graph, track, views, decisions, groups=None, trace=None):
    items = []
    for d in decisions:
        key = d["b"] if d["a"] == track else d["a"]
        a, b = views[track], views[key]
        cosine = d.get("cosine")
        base = None if cosine is None else (1 + max(-1, min(1, cosine))) / 2
        components = (
            score(graph, a, b, cosine, **VARIANTS["combined"])
            if base is not None
            else dict(score=None, reason="no_descriptor")
        )
        barrier = link_barrier(graph, a, b)
        value = components["score"]
        if value is None:
            barrier = components["reason"]
        elif barrier == "overlap_conflict":
            value = None
        elif not barrier and value < MIN_SCORE:
            barrier = "below_floor"
        edge = graph.get_edge_data(
            components.get("source"), components.get("target"), {}
        )
        action = None
        if trace is not None:
            left, right = sorted((key, track))
            ambiguous = trace["ambiguous"]
            rival = b.camera in ambiguous.get(track, []) or a.camera in ambiguous.get(
                key, []
            )
            action = (
                trace["attempts"].get(left, {}).get(right)
                or barrier
                or ("ambiguous" if rival else "not_mutual")
            )
        items.append(
            dict(
                track=key,
                camera=b.camera,
                start=b.start,
                end=b.end,
                cosine=cosine,
                appearance=base,
                combined=value,
                components=components,
                bounds=edge.get("seconds"),
                barrier=barrier,
                confidence=None,
                band="Excluded"
                if value is None
                else "Review only"
                if barrier
                else "Candidate",
                recorded=d["variants"]["combined"],
                review_action=action,
                same_group=groups[key] == groups[track] if groups else None,
            )
        )
    for mode in ("appearance", "combined"):
        items.sort(key=lambda r: (r[mode] is None, -(r[mode] or 0), r["track"]))
        for rank, row in enumerate(items, 1):
            row[mode + "_rank"] = rank
    return items


@router.get("/runs/{rid}/match-review")
def match_review(
    rid: UUID,
    track: str,
    session: SessionDep,
    revision_id: Hash | None = None,
    order: Literal["appearance", "combined"] = "combined",
    limit: Limit = 10,
    offset: Offset = 0,
):
    start = perf_counter()
    row = fetch(session, rid, completed=True)
    graph = decode(topology(rid, session))
    groups = None
    trace = None
    if revision_id:
        snapshot = revision(session, rid, revision_id)
        graph = overlay(graph, snapshot)
        if snapshot["routes"]:
            review = result(rid, revision_id, session)
            groups = review["after"] if review else None
            if review and snapshot.get("link_policy"):
                trace = review.get("trace")
    t = db.tracks.c
    views = {}
    original = {}
    for r in session.execute(
        select(t.key, t.camera, t.start_us, t.end_us, t.identity).where(
            t.run_id == row.id
        )
    ):
        views[r.key] = View(
            r.camera,
            r.start_us / 1e6 if r.start_us is not None else None,
            r.end_us / 1e6 if r.end_us is not None else None,
        )
        original[r.key] = r.identity
    if track not in views:
        raise HTTPException(404, "Unknown track")
    if graph.graph["id"] == row.graph_id:
        groups = original
    d = db.decisions.c
    decisions = list(
        session.scalars(
            select(d.payload).where(
                d.run_id == row.id, (d.left_key == track) | (d.right_key == track)
            )
        )
    )
    ready = perf_counter()
    items = compare(graph, track, views, decisions, groups, trace)
    if order == "appearance":
        items.sort(key=lambda r: r["appearance_rank"])
    end = perf_counter()
    return dict(
        graph=graph.graph["id"],
        source_graph=row.graph_id,
        model=row.model_id,
        total=len(items),
        excluded=sum(r["combined"] is None for r in items),
        floor=MIN_SCORE,
        margin=MARGIN,
        confidence=None,
        lookup_ms=round((ready - start) * 1000, 2),
        ranking_ms=round((end - ready) * 1000, 2),
        items=items[offset : offset + limit],
    )
