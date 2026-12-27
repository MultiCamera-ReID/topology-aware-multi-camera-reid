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
type Review = {
  coverage: {
    camera_id: string;
    covered_seconds: number;
    missing_seconds: number;
    index_gaps: Gap[];
  }[];
  track_counts: Record<string, number>;
  sample_counts: Record<string, number>;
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

export function MapGeneration({
  site,
  zone,
  cameras,
  disabled,
  onDraft,
}: {
  site: string;
  zone: string;
  cameras: Camera[];
  disabled: boolean;
  onDraft: (suggestion: MapSuggestion, run: string) => string;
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
  const [draftMessage, setDraftMessage] = useState("");
  const [dismissed, setDismissed] = useState<number[]>([]);
  const workspaceActive = useWorkspaceActive();
  const working = Boolean(run && active(run));
  const review = run?.review;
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
    operationsApi<{
      archive: { starts_at: string | null; ends_at: string | null };
    }>(`/v2/sites/${site}/indexing-schedules/workspace`)
      .then(({ archive }) => {
        if (!current || !archive.starts_at || !archive.ends_at) return;
        const first = Date.parse(archive.starts_at);
        const last = Date.parse(archive.ends_at);
        setStart((previous) => previous || local(first));
        setEnd(
          (previous) => previous || local(Math.min(last, first + 3600_000)),
        );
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
    setDraftMessage("");
    setDismissed([]);
    if (run?.state === "review") setRun(undefined);
  }

  async function submit(path: string, body?: object) {
    setBusy(true);
    setError("");
    setPollError("");
    try {
      setRun(await operationsApi<Run>(url + path, "POST", body));
      if (body) {
        setDismissed([]);
        setDraftMessage("");
      }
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
      <summary>Generate camera map</summary>
      <div className="archive-ops">
        <p>
          Suggest camera connections from footage that is already indexed.
          Review the evidence before adding connections to your draft.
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
                  {camera.name}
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
            Review generation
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
                  <p>
                    {review.sample_counts[camera.camera_id]} of{" "}
                    {review.track_counts[camera.camera_id]} compatible tracks
                    selected
                  </p>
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
                  Generate suggestions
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
              Generation status <span className="ops-pill">{run.state}</span>
            </h3>
            {run.state !== "cancelled" && (
              <p role="status">
                {run.pairs_done} of {run.pairs_total} camera pairs compared
                {working && ". Controls take effect between camera pairs."}
              </p>
            )}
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
                  Cancel generation
                </button>
              </div>
            )}
          </section>
        )}
        {run?.result && runId && (
          <section className="ops-card">
            <h3>{run.result.suggestions.length} experimental connections</h3>
            <p>
              {(run.result.metrics.comparisons ?? 0).toLocaleString()}{" "}
              comparisons across eligible tracks · {run.result.weak_routes}{" "}
              routes below the support threshold.
            </p>
            {!run.result.suggestions.length && (
              <p>
                {run.review.clocks_verified
                  ? "No connection had enough independent evidence. Try a different indexed window or draw connections manually."
                  : "Clock synchronization was unverified. Review a new window after checking camera clocks to generate connections."}
              </p>
            )}
            {draftMessage && <p role="status">{draftMessage}</p>}
            {run.result.suggestions.map(
              (suggestion, index) =>
                !dismissed.includes(index) && (
                  <SuggestionCard
                    key={index}
                    site={site}
                    zone={zone}
                    name={name}
                    runId={runId}
                    suggestion={suggestion}
                  >
                    <div className="ops-line">
                      <button
                        disabled={disabled}
                        onClick={() =>
                          setDraftMessage(onDraft(suggestion, runId))
                        }
                      >
                        Add to draft map
                      </button>
                      <button
                        onClick={() => setDismissed([...dismissed, index])}
                      >
                        Hide suggestion
                      </button>
                    </div>
                  </SuggestionCard>
                ),
            )}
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
