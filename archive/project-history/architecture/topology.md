# M4 versioned camera topology

M4 lets an operator configure how registered cameras relate to one another.
This graph is site-specific, revisioned and available before any footage is
indexed. It is a context source for later camera-scope planning and person
association; M4 does not claim identity accuracy improvements by itself.

## Configure a site

Open Camera registry, select a site and use **Camera topology**. Add a directed
transition for movement from camera A to camera B, with fastest, typical and
slowest travel seconds. Add the reverse transition separately when movement in
the other direction is plausible. Add **overlapping camera views** for a
synchronized shared scene; overlap is symmetric and has no travel time. Distance
is optional. Every edge records uncertainty, a short evidence/provenance label,
and optional effective timestamps with explicit offsets.

Keep values conservative. Mark a route high uncertainty until a site map,
operator check or observations support it. High-uncertainty edges remain visible
but are surfaced as review warnings. A camera without an edge is reported as
unconnected; no route is inferred from camera numbering or folder names.

## API and revision contract

- `GET /v2/sites/{site}/topology` returns camera IDs/names, the current complete
  edge set, its revision and validation warnings. Before the first publish,
  revision is `0` and the edge set is empty.
- `POST /v2/sites/{site}/topology` accepts `expected_revision` and the complete
  replacement edge set. The site row is locked while the revision check and
  insert run. A stale edit returns `409`; validation errors return `422`.
- `GET /v2/sites/{site}/topology/history` lists the most recent 100 published
  snapshots. Snapshots cannot be updated or deleted; correction means publishing
  a new revision.

Edges must refer to cameras registered at that site. A transition needs three
finite, ordered travel bounds within one day. A camera cannot connect to itself.
Duplicate relationships with intersecting effective periods are rejected.
Each overlap pair uses canonical camera-ID order and represents both directions.
The database has an immutability trigger for published revisions.

Migration `0009_site_topology` adds the snapshot table. It does not rewrite
recordings, registry data or V1 runs. Topology is intentionally not copied into
old run-scoped graphs: a future search must pin the selected site revision into
its own plan/result provenance.

## Verification and limits

The current validation report identifies cameras without any configured
relationship and transitions marked high uncertainty. API tests cover save and
reload, stale revision conflicts, cross-site references, duplicate intervals,
overlap entries and immutable history. Unit tests cover self-links, timezone
requirements and travel-bound ordering. M4 stores and validates operator
configuration; physical truth still needs site evidence. Search ranking does
not consume this graph until later milestones integrate a revision-pinned plan.

No customer building topology or recorder access was available during this
student-project development. Do not label a map as verified until a site owner
or measured observation confirms it. Future M8 evaluation must compare the same
queries with and without topology and report clock quality and missing footage.
