import { useState } from "react";
import { type Directory, useData } from "./evidence";
import "./match-review.css";

type Candidate = {
  track: string;
  camera: number;
  start: number | null;
  end: number | null;
  cosine: number | null;
  appearance: number | null;
  combined: number | null;
  appearance_rank: number;
  combined_rank: number;
  components: {
    source?: number;
    target?: number;
    gap_s?: number;
    delta_s?: number;
    reason: string;
    adjacency_delta?: number;
    timing_delta?: number;
  };
  bounds: number[] | null;
  barrier: string | null;
  band: string;
  recorded: [number | null, string, string];
  review_action?: string | null;
  same_group: boolean | null;
};
type Comparison = {
  items: Candidate[];
  total: number;
  excluded: number;
  graph: string;
  source_graph: string;
  model: string;
  floor: number;
  margin: number;
  lookup_ms: number;
  ranking_ms: number;
};
const value = (n?: number | null) => (n == null ? "Unavailable" : n.toFixed(4));
const time = (n?: number | null) =>
  n == null ? "Unavailable" : n.toFixed(2) + " s";
const delta = (n = 0) => (n > 0 ? "+" : "") + n.toFixed(4);
const human = (s: string) => s.replaceAll("_", " ");

export function MatchReview({
  run,
  track,
  people,
}: {
  run: string;
  track: string;
  people: Directory;
}) {
  const [order, sort] = useState("combined"),
    [revision, select] = useState(""),
    [page, go] = useState(0);
  const revisions = useData<{ id: string; routes: unknown[] }[]>(run + "/maps");
  const { data, failed, retry } = useData<Comparison>(
    run +
      "/match-review?track=" +
      encodeURIComponent(track) +
      "&order=" +
      order +
      "&offset=" +
      page * 10 +
      (revision ? "&revision_id=" + revision : ""),
  );
  return (
    <section className="pairReview">
      <h3>Match evidence</h3>
      <p>
        Identity confidence unavailable. Scores measure similarity and route
        support.
      </p>
      <div className="pairControls">
        <label>
          Sort candidates
          <select
            value={order}
            onChange={(e) => {
              sort(e.target.value);
              go(0);
            }}
          >
            <option value="combined">Topology aware</option>
            <option value="appearance">Appearance only</option>
          </select>
        </label>
        <label>
          Camera map
          <select
            value={revision}
            onChange={(e) => {
              select(e.target.value);
              go(0);
            }}
          >
            <option value="">Original graph</option>
            {revisions.data?.map((r, i) => (
              <option key={r.id} value={r.id}>
                Revision {revisions.data!.length - i} · {r.id.slice(0, 8)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {revisions.failed && (
        <button onClick={revisions.retry}>Revisions unavailable · Retry</button>
      )}
      {failed ? (
        <button onClick={retry}>Rankings unavailable · Retry</button>
      ) : !data ? (
        <p>Loading rankings…</p>
      ) : (
        <>
          <p>
            {data.total} cross-camera candidates · {data.excluded} excluded from
            map linking and kept for comparison
          </p>
          <small>
            Lookup {data.lookup_ms} ms · Ranking {data.ranking_ms} ms · Raw
            score floor {data.floor} · Rival margin {data.margin}
          </small>
          <small>
            Person numbers come from the original recording. Open a candidate
            for the recorded decision and scoring details.
          </small>
          {data.items.map((r) => {
            const c = r.components;
            return (
              <details key={r.track} className="pairRow">
                <summary>
                  <b>
                    Person {people[r.track]?.number ?? "?"} · Camera {r.camera}{" "}
                    · {r.band}
                  </b>
                  <span>
                    Appearance #{r.appearance_rank} · {value(r.appearance)}
                  </span>
                  <span>
                    Topology #{r.combined_rank} ·{" "}
                    {r.combined == null ? "Excluded" : value(r.combined)}
                  </span>
                  <small>
                    {human(r.barrier || c.reason)}
                    {c.reason === "unknown_route"
                      ? " · Appearance fallback"
                      : ""}{" "}
                    · Gap {time(c.gap_s)}
                  </small>
                </summary>
                <p>
                  Raw cosine {value(r.cosine)} · Appearance{" "}
                  {value(r.appearance)} · Adjacency {delta(c.adjacency_delta)} ·
                  Timing {delta(c.timing_delta)}
                </p>
                <p>
                  {c.source != null && (
                    <>
                      Camera {c.source} → {c.target} ·{" "}
                    </>
                  )}
                  Midpoint difference {time(c.delta_s)} · Travel range{" "}
                  {r.bounds
                    ? time(r.bounds[0]) + " – " + time(r.bounds[2])
                    : "Unavailable"}
                </p>
                <p>
                  Map rule · {human(c.reason)}
                  {r.barrier && r.barrier !== c.reason
                    ? " · " + human(r.barrier)
                    : ""}
                </p>
                <p>
                  Original decision · {human(r.recorded[2])} ·{" "}
                  {human(r.recorded[1])} · {value(r.recorded[0])}
                </p>
                <p>
                  Selected map ·{" "}
                  {r.review_action && human(r.review_action) + " · "}
                  {r.same_group === null
                    ? "Reassociation pending"
                    : r.same_group
                      ? "Same group"
                      : "Separate groups"}
                </p>
                <small>
                  {r.track} · {time(r.start)} – {time(r.end)}
                </small>
              </details>
            );
          })}
          {data.total > 10 && (
            <div className="pairControls">
              <button disabled={!page} onClick={() => go(page - 1)}>
                Previous candidates
              </button>
              <span>
                {page + 1} / {Math.ceil(data.total / 10)}
              </span>
              <button
                disabled={(page + 1) * 10 >= data.total}
                onClick={() => go(page + 1)}
              >
                Next candidates
              </button>
            </div>
          )}
          <details>
            <summary>Ranking provenance</summary>
            <small>
              Anchor {track}
              <br />
              Graph {data.graph}
              <br />
              Original {data.source_graph}
              <br />
              Encoder {data.model}
            </small>
          </details>
        </>
      )}
    </section>
  );
}
