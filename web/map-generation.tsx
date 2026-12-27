import { useWorkspaceActive } from "./workspace-active";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Watch } from "./archive";
import { operationsApi, storageSize } from "./indexing-panel";
import "./archive-operations.css";

export type Camera = { id: string; name: string };
type Gap = { starts_at: string; ends_at: string; reason: string };
type Sighting = {
  camera_id: string;
  revision_id: string;
  media_id: string | null;
  observed_at: string | null;
  recording_start: string;
  recording_end: string;
};
export type MapSuggestion = {
  source_camera_id: string;
  target_camera_id: string;
  relationship: "transition" | "overlap";
  travel_seconds: [number, number, number] | null;
  uncertainty: "high";
  support: number;
  examples: { sightings: Sighting[]; gap: number | null; similarity: number }[];
};
export type MapReviewPolicy = { rejected: string[]; protected: string[] };
export type ReviewSuggestion = (suggestion: MapSuggestion, run: string) => void;

type Preview = Pick<Sighting, "revision_id" | "recording_start" | "recording_end" | "observed_at">;
type Review = {
  coverage: {
    camera_id: string;
    covered_seconds: number;
    missing_seconds: number;
    index_gaps: Gap[];
  }[];
  track_counts: Record<string, number>;
  sample_counts: Record<string, number>;
  previews?: Record<string, Preview>;
  starts_at: string;
  ends_at: string;
  comparisons: number;
  estimated_seconds: number;
  temporary_bytes: number;
  retained_bytes: number;
  free_bytes: number | null;
  reserve_bytes: number;
  clocks_verified: boolean;
  reason: string | null;
};
export type Run = {
  id: string | null;
  state:
    | "review"
    | "queued"
    | "running"
    | "paused"
    | "completed"
    | "failed"
    | "cancelled";
  review: Review;
  result?: {
    suggestions: MapSuggestion[];
    weak_routes: number;
    changes?: { new: string[]; updated: string[]; withdrawn: MapSuggestion[] };
    metrics: Record<string, number>;
  };
  error?: string;
  pairs_done: number;
  pairs_total: number;
};

const active = (run: Run) =>
  ["queued", "running", "paused"].includes(run.state);
const duration = (seconds: number) =>
  seconds < 60
    ? `${Math.round(seconds)} sec`
    : `${(seconds / 60).toFixed(1)} min`;
const gapLabels: Record<string, string> = {
  unavailable: "No readable recording",
  unindexed: "Ready to index",
  pending: "Awaiting indexing",
  failed: "Indexing failed",
  expired: "Index expired",
  index_changed: "Index changed",
};

export function connectionKey(edge: Pick<MapSuggestion, "relationship" | "source_camera_id" | "target_camera_id">) {
  const cameras = [edge.source_camera_id, edge.target_camera_id];
  if (edge.relationship === "overlap") cameras.sort();
  return [edge.relationship, ...cameras].join(":");
}

export function suggestionProtected(edge: MapSuggestion, policy: MapReviewPolicy) {
  return policy.protected.some((key) => {
    const [, a, b] = key.split(":");
    return [edge.source_camera_id, edge.target_camera_id].includes(a) &&
      [edge.source_camera_id, edge.target_camera_id].includes(b);
  });
}

export function SuggestionQueue({
  suggestions, runId, name, policy, published, drafted, onReview,
}: {
  suggestions: MapSuggestion[];
  runId: string;
  name: (id: string) => string;
  policy: MapReviewPolicy;
  published: string[];
  drafted: string[];
  onReview: ReviewSuggestion;
}) {
  const unique = new Map(suggestions.map((edge) => [connectionKey(edge), edge]));
  const pending = [...unique].filter(([key]) => !policy.rejected.includes(key));
  if (!pending.length) return <p>{unique.size ? "All proposed connections have been rejected." : "No suggestions in this check."}</p>;
  return (
    <ul className="map-suggestion-queue">
      {pending.map(([key, edge]) => (
        <li key={key}>
          <button onClick={() => onReview(edge, runId)}>
            Review {name(edge.source_camera_id)} {edge.relationship === "overlap" ? "↔" : "→"} {name(edge.target_camera_id)}
          </button>
          <small>{suggestionProtected(edge, policy) ? "Protected camera pair" :
            published.includes(key) ? "Already on the published map" :
            drafted.includes(key) ? "Already in the draft" :
            `${edge.support} separate time windows`}</small>
        </li>
      ))}
    </ul>
  );
}

export function MapGeneration({
  site,
  zone,
  cameras,
  policy,
  published,
  drafted,
  onReview,
}: {
  site: string;
  zone: string;
  cameras: Camera[];
  policy: MapReviewPolicy;
  published: string[];
  drafted: string[];
  onReview: ReviewSuggestion;
}) {
  const url = `/v2/sites/${site}/topology/generation`;
  const [opened, setOpened] = useState(false);
  const [selected, setSelected] = useState(
    cameras.slice(0, 24).map(({ id }) => id),
  );
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [verified, setVerified] = useState(false);
  const [run, setRun] = useState<Run>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [pollError, setPollError] = useState("");
  const [readyCameras, setReadyCameras] = useState<Record<string, number>>();
  const workspaceActive = useWorkspaceActive();
  const working = Boolean(run && active(run));
  const review = run?.review;
  const suggestions = [...new Map((run?.result?.suggestions ?? [])
    .map((edge) => [connectionKey(edge), edge])).values()];
  const name = (id: string) =>
    cameras.find((camera) => camera.id === id)?.name ?? id;
  const stamp = (value: string) =>
    new Date(value).toLocaleString(undefined, { timeZone: zone });

  useEffect(() => {
    if (!opened) return;
    let current = true;
    const local = (value: number) =>
      new Date(value)
        .toLocaleString("sv-SE", { timeZone: zone, hour12: false })
        .replace(" ", "T");
    Promise.all([
      operationsApi<{archive: { starts_at: string | null; ends_at: string | null }}>
        (`/v2/sites/${site}/indexing-schedules/workspace`),
      operationsApi<{cameras: {camera_id: string; searchable_seconds: number; latest_searchable: string | null}[]}>
        (`/v2/sites/${site}/indexing-schedules/coverage`),
    ])
      .then(([{ archive }, { cameras: coverage }]) => {
        if (!current) return;
        setReadyCameras(Object.fromEntries(coverage.map((camera) => [camera.camera_id, camera.searchable_seconds])));
        if (!archive.starts_at || !archive.ends_at) return;
        const first = Date.parse(archive.starts_at);
        const lastIndexed = Math.max(...coverage.map((camera) => Date.parse(camera.latest_searchable ?? "") || 0));
        const last = lastIndexed || Math.min(Date.parse(archive.ends_at), first + 3600_000);
        setStart((previous) => previous || local(Math.max(first, last - 3600_000)));
        setEnd((previous) => previous || local(last));
      })
      .catch(() => {});
    operationsApi<Run[]>(url)
      .then((runs) => {
        if (current)
          setRun((previous) => previous ?? (runs.find(active) || runs[0]));
      })
      .catch((failure) => {
        if (current) setError(failure.message);
      });
    return () => {
      current = false;
    };
  }, [opened, site, url, zone]);

  const runId = run?.id;
  useEffect(() => {
    if (!workspaceActive || !opened || !working || !runId || busy) return;
    let current = true;
    let timer: ReturnType<typeof setTimeout>;
    const refresh = async () => {
      try {
        const updated = await operationsApi<Run>(`${url}/${runId}`);
        if (current) {
          setRun(updated);
          setPollError("");
        }
      } catch (failure) {
        if (current) setPollError((failure as Error).message);
      }
      if (current) timer = setTimeout(refresh, 1200);
    };
    timer = setTimeout(refresh, 900);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [opened, working, runId, busy, url, workspaceActive]);

  function updateSelection() {
    setError("");
    if (run?.state === "review") setRun(undefined);
  }

  async function submit(path: string, body?: object) {
    setBusy(true);
    setError("");
    setPollError("");
    try {
      setRun(await operationsApi<Run>(url + path, "POST", body));
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function preview(event: FormEvent) {
    event.preventDefault();
    void submit("/preview", {
      camera_ids: selected,
      window: { start, end, timezone: zone },
      clocks_verified: verified,
    });
  }

  return (
    <details
      className="site-map-history map-generation"
      onToggle={(event) => setOpened(event.currentTarget.open)}
    >
      <summary>Suggest once</summary>
      <div className="archive-ops">
        <p>
          Check a time window for possible connections using searchable footage.
          Review each suggestion before adding it to your draft.
        </p>
        <form className="ops-card" onSubmit={preview}>
          <fieldset disabled={busy || working}>
            <legend>Camera coverage to compare</legend>
            <div className="ops-line">
              <label>
                Start ({zone}){" "}
                <input
                  type="datetime-local"
                  step="1"
                  required
                  value={start}
                  onChange={(event) => {
                    setStart(event.target.value);
                    updateSelection();
                  }}
                />
              </label>
              <label>
                End ({zone}){" "}
                <input
                  type="datetime-local"
                  step="1"
                  required
                  value={end}
                  onChange={(event) => {
                    setEnd(event.target.value);
                    updateSelection();
                  }}
                />
              </label>
            </div>
            <p>Choose 2 to 24 cameras.</p>
            {readyCameras && selected.filter((id) => (readyCameras[id] ?? 0) > 0).length < 2 && (
              <p>Fewer than two selected cameras have searchable footage. Select more cameras or check <a href={`/registry?site=${site}#indexing`}>background indexing</a>.</p>
            )}
            <div className="ops-line">
              <button
                type="button"
                onClick={() => {
                  setSelected([]);
                  updateSelection();
                }}
              >
                Clear cameras
              </button>
              {cameras.length <= 24 && (
                <button
                  type="button"
                  onClick={() => {
                    setSelected(cameras.map(({ id }) => id));
                    updateSelection();
                  }}
                >
                  Select all cameras
                </button>
              )}
            </div>
            <div className="map-generation-cameras">
              {cameras.map((camera) => (
                <label key={camera.id}>
                  <input
                    type="checkbox"
                    checked={selected.includes(camera.id)}
                    disabled={
                      selected.length === 24 && !selected.includes(camera.id)
                    }
                    onChange={(event) => {
                      setSelected(
                        event.target.checked
                          ? [...selected, camera.id]
                          : selected.filter((id) => id !== camera.id),
                      );
                      updateSelection();
                    }}
                  />{" "}
                  {camera.name} {readyCameras && <small>{duration(readyCameras[camera.id] ?? 0)} searchable</small>}
                </label>
              ))}
            </div>
            <label className="map-generation-clock">
              <input
                type="checkbox"
                checked={verified}
                onChange={(event) => {
                  setVerified(event.target.checked);
                  updateSelection();
                }}
              />{" "}
              I verified that these camera clocks were synchronized during this
              time.
            </label>
            <small>
              Unverified or incompatible clocks are excluded from connection
              suggestions.
            </small>
          </fieldset>
          <button
            type="submit"
            disabled={busy || working || selected.length < 2}
          >
            Check coverage and cost
          </button>
        </form>
        {error && <p role="alert">{error}</p>}
        {review && (
          <section className="ops-preview">
            <h3>Coverage and estimated cost</h3>
            <p>
              {stamp(review.starts_at)} to {stamp(review.ends_at)} ({zone})
            </p>
            <p>
              About {duration(review.estimated_seconds)} for up to{" "}
              {review.comparisons.toLocaleString()} track comparisons once
              processing starts. Actual time depends on server load.
            </p>
            <p>
              Estimated temporary data {storageSize(review.temporary_bytes)}.
              Saved report {storageSize(review.retained_bytes)}. Evidence volume
              free space {storageSize(review.free_bytes)} with a{" "}
              {storageSize(review.reserve_bytes)} reserve. The report uses the
              application database, which may be on another volume.
            </p>
            <p>
              Uses existing features and footage references. Started runs and
              their reports expire after seven days.
            </p>
            <div className="ops-grid">
              {review.coverage.map((camera) => (
                <div className="ops-card" key={camera.camera_id}>
                  <strong>{name(camera.camera_id)}</strong>
                  <p>
                    {duration(camera.covered_seconds)} indexed ·{" "}
                    {duration(camera.missing_seconds)} missing
                  </p>
                  <p>{review.sample_counts[camera.camera_id] ? "Ready to compare" : "No compatible tracks in this window"}</p>
                  {review.previews?.[camera.camera_id] && (() => {
                    const preview = review.previews[camera.camera_id];
                    return <Watch site={site} id={preview.revision_id} start={preview.recording_start}
                      end={preview.recording_end} at={preview.observed_at ?? preview.recording_start}
                      label={`indexed footage from ${name(camera.camera_id)}`} zone={zone} />;
                  })()}
                  {camera.index_gaps.length > 0 && (
                    <details>
                      <summary>See coverage gaps</summary>
                      <ul>
                        {camera.index_gaps.map((gap, index) => (
                          <li key={index}>
                            {stamp(gap.starts_at)} to {stamp(gap.ends_at)} ·{" "}
                            {gapLabels[gap.reason] ?? gap.reason}
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </div>
              ))}
            </div>
            {review.reason && <p role="status">{review.reason}</p>}
            {run.state === "review" && runId && (
              <div className="ops-line">
                <button
                  className="ops-primary"
                  disabled={busy}
                  onClick={() => void submit(`/${runId}/start`)}
                >
                  Start one-time check
                </button>
                <button
                  disabled={busy}
                  onClick={() => void submit(`/${runId}/cancel`)}
                >
                  Cancel review
                </button>
              </div>
            )}
          </section>
        )}
        {run && run.state !== "review" && (
          <section className="ops-card">
            <h3>
              One-time check <span className="ops-pill">{run.state}</span>
            </h3>
            {run.state !== "cancelled" && (
              <p role="status">
                {run.pairs_done} of {run.pairs_total} camera pairs compared
                {working && ". Controls take effect between camera pairs."}
              </p>
            )}
            {working && <progress aria-label="Camera pairs compared" max={run.pairs_total} value={run.pairs_done} />}
            {run.state === "cancelled" && <p>Check cancelled. Choose a window to run another check.</p>}
            {run.error && <p role="alert">{run.error}</p>}
            {pollError && (
              <p role="alert">Progress refresh failed. {pollError}</p>
            )}
            {working && (
              <div className="ops-line">
                {run.state === "paused" ? (
                  <button
                    disabled={busy}
                    onClick={() => void submit(`/${runId}/resume`)}
                  >
                    Resume generation
                  </button>
                ) : (
                  <button
                    disabled={busy}
                    onClick={() => void submit(`/${runId}/pause`)}
                  >
                    Pause generation
                  </button>
                )}
                <button
                  disabled={busy}
                  onClick={() => void submit(`/${runId}/cancel`)}
                >
                  Cancel check
                </button>
              </div>
            )}
          </section>
        )}
        {run?.result && runId && (
          <section className="ops-card">
            <h3>{suggestions.length} suggested {suggestions.length === 1 ? "connection" : "connections"}</h3>
            {run.review.coverage.some((camera) => camera.missing_seconds > 0) &&
              <p>This check used the searchable portions of the selected window. Review coverage gaps above.</p>}
            <p>
              {(run.result.metrics.comparisons ?? 0).toLocaleString()}{" "}
              comparisons across eligible tracks · {run.result.weak_routes}{" "}
              routes below the support threshold.
            </p>
            {!suggestions.length && (
              <p>
                {run.review.clocks_verified
                  ? "No connection had enough independent evidence. Try a different indexed window or draw connections manually."
                  : "Clock synchronization was unverified. Review a new window after checking camera clocks to generate connections."}
              </p>
            )}
            {suggestions.length > 0 && <SuggestionQueue suggestions={suggestions}
              runId={runId} name={name} policy={policy} published={published} drafted={drafted} onReview={onReview} />}
          </section>
        )}
      </div>
    </details>
  );
}

export function SuggestionCard({
  site,
  zone,
  name,
  runId,
  suggestion,
  children,
}: {
  site: string;
  zone: string;
  name: (id: string) => string;
  runId: string;
  suggestion: MapSuggestion;
  children: ReactNode;
}) {
  const stamp = (value: string) =>
    new Date(value).toLocaleString(undefined, { timeZone: zone });
  return (
    <article className="ops-card">
      <h3>
        {name(suggestion.source_camera_id)}{" "}
        {suggestion.relationship === "overlap" ? "↔" : "→"}{" "}
        {name(suggestion.target_camera_id)}
      </h3>
      <p>
        {suggestion.relationship === "overlap"
          ? "Possible overlapping views"
          : "Possible travel direction"}{" "}
        · {suggestion.support} separate time windows · High uncertainty
      </p>
      {suggestion.travel_seconds && (
        <p>
          Estimated travel time{" "}
          {suggestion.travel_seconds
            .map((value) => value.toFixed(2))
            .join(" / ")}{" "}
          seconds (lower / typical / upper).
        </p>
      )}
      <details>
        <summary>Review evidence examples</summary>
        {suggestion.examples.map((example, exampleIndex) => (
          <div className="ops-card" key={exampleIndex}>
            <p>
              Example {exampleIndex + 1} · Similarity score{" "}
              {example.similarity.toFixed(3)}
              {example.gap == null
                ? " · Simultaneous footage"
                : ` · ${example.gap.toFixed(2)} sec apart`}
            </p>
            <div className="ops-grid">
              {example.sightings.map((sighting) => (
                <div key={sighting.camera_id}>
                  <p>
                    {name(sighting.camera_id)}
                    {sighting.observed_at &&
                      ` · ${stamp(sighting.observed_at)}`}
                  </p>
                  {sighting.media_id && (
                    <EvidenceImage
                      url={`/v2/sites/${site}/topology/generation/${runId}/evidence/${sighting.media_id}`}
                      camera={name(sighting.camera_id)}
                    />
                  )}
                  {sighting.observed_at && (
                    <Watch
                      site={site}
                      id={sighting.revision_id}
                      start={sighting.recording_start}
                      end={sighting.recording_end}
                      at={sighting.observed_at}
                      label={name(sighting.camera_id)}
                      zone={zone}
                    />
                  )}
                </div>
              ))}
            </div>
          </div>
        ))}
      </details>
      {children}
    </article>
  );
}

function EvidenceImage({ url, camera }: { url: string; camera: string }) {
  const [failed, setFailed] = useState(false);
  return failed ? (
    <small>Saved image unavailable.</small>
  ) : (
    <img
      className="map-generation-example"
      loading="lazy"
      src={url}
      alt={`Indexed observation from ${camera}`}
      onError={() => setFailed(true)}
    />
  );
}
