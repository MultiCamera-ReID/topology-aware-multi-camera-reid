"""Manual graph overlays and independent combined-association reviews."""

from collections import Counter, defaultdict
from itertools import combinations
from typing import Annotated, Literal, Self

import numpy as np
from pydantic import Field, model_validator

from app.api.contracts import Body, Camera
from app.association.resolve import LINK_POLICY, VARIANTS, Segment, resolve
from app.reid.registry import fingerprint
from app.topology.scoring import View, score

Hash = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
Time = Annotated[float, Field(ge=0, le=86400)]
Coordinate = Annotated[float, Field(ge=0, le=1)]


class Route(Body):
    source: Camera
    target: Camera
    kind: Literal["link", "blocked", "overlap"]
    minimum: Time
    maximum: Time
    distance: float | None = Field(default=None, ge=0, le=100000)
    speed: float = Field(gt=0, le=200)
    confirmed: bool = False

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.source == self.target or self.minimum > self.maximum:
            raise ValueError("Invalid direction or travel times")
        if self.distance is not None and (
            not self.confirmed
            or self.distance / self.speed > self.maximum
            or self.kind != "link"
        ):
            raise ValueError(
                "Confirm the measured route distance and check speed and time"
            )
        return self


class Revision(Body):
    parent: Hash | None = None
    plan: Hash | None = None
    positions: dict[Camera, tuple[Coordinate, Coordinate]]
    width_m: float | None = Field(default=None, gt=0, le=100000)
    routes: list[Route] = Field(max_length=56)

    def snapshot(self, run, base, cameras):
        if set(self.positions) != set(cameras) or self.width_m and not self.plan:
            raise ValueError("Check cameras and floor plan")
        edges = {}
        for route in self.routes:
            pair = route.source, route.target
            if pair in edges or not set(pair) <= set(cameras):
                raise ValueError("Duplicate or unknown route")
            edges[pair] = (
                route.model_dump()
                if route.kind != "blocked"
                else dict(source=pair[0], target=pair[1], kind="blocked")
            )
        data = self.model_dump(mode="json")
        data["routes"].sort(key=lambda r: (r["source"], r["target"]))
        data["base"] = base
        data["scoring"] = (
            fingerprint([run, base, LINK_POLICY, [edges[k] for k in sorted(edges)]])
            if edges
            else base
        )
        data["link_policy"] = LINK_POLICY
        data["id"] = fingerprint([run, data])
        return data


def overlay(graph, snapshot):
    if graph.graph["id"] != snapshot["base"]:
        raise ValueError("Wrong source graph")
    result = graph.copy()
    for item in snapshot["routes"]:
        r = Route.model_validate(item)
        if result.has_edge(r.source, r.target):
            result.remove_edge(r.source, r.target)
        result.add_edge(
            r.source,
            r.target,
            override=item,
            adjacent=r.kind != "blocked",
            overlap=r.kind == "overlap",
            seconds=[r.minimum, (r.minimum + r.maximum) / 2, r.maximum],
        )
    result.graph["id"] = snapshot["scoring"]
    result.graph["link_policy"] = snapshot.get("link_policy")
    return result


def review(graph, rows, run, encoder):
    tracks = []
    before = {}

    def seconds(t):
        return t / 1e6 if t is not None else None

    for row in sorted(rows, key=lambda r: r.key):
        view = View(row.camera, seconds(row.start_us), seconds(row.end_us))
        vector = (
            None
            if row.embedding is None
            else np.asarray(row.embedding, dtype=np.float32)
        )
        tracks.append(Segment(row.key, run, encoder, view, vector))
        before[row.key] = row.identity
    n = len(tracks)
    matrix = np.full((n, n), -np.inf)
    reasons = Counter()
    for i, j in combinations(
        [i for i, t in enumerate(tracks) if t.vector is not None], 2
    ):
        a, b = tracks[i], tracks[j]
        if a.view.camera == b.view.camera:
            continue
        d = score(
            graph, a.view, b.view, float(a.vector @ b.vector), **VARIANTS["combined"]
        )
        reasons[d["reason"]] += 1
        if d["score"] is not None:
            matrix[i, j] = matrix[j, i] = d["score"]
    trace = {}
    after, _ = resolve(
        graph,
        tracks,
        matrix,
        strict=graph.graph.get("link_policy") == LINK_POLICY,
        trace=trace,
    )

    def groups(mapping):
        result = defaultdict(list)
        for k, v in mapping.items():
            result[v].append(k)
        return result

    old, new = groups(before), groups(after)
    changed = [k for k in before if old[before[k]] != new[after[k]]]
    return dict(
        scoring=graph.graph["id"],
        trace=trace,
        encoder=encoder,
        tracks=n,
        original=len(old),
        revised=len(new),
        reasons=reasons,
        changed=changed,
        before=before,
        after=after,
    )
