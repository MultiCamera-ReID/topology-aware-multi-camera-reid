import { Watch } from "./archive";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { ArrowLeft, Search, SlidersHorizontal } from "lucide-react";
import "./search-plan.css";

type Site = {
  id: string;
  name: string;
  timezone: string;
  has_archive?: boolean;
};
type Camera = { id: string; name: string; location_id: string | null };
type Location = { id: string; name: string; parent_id: string | null };
type Capability = {
  intent: string;
  state: string;
  evidence?: string;
  reason?: string;
};
type Interpretation = {
  status: string;
  intent?: string;
  subject?: string | null;
  attributes?: { colors?: string[]; clothing?: string[] };
  location?: {
    id: string;
    name: string;
    relation: string;
    camera_ids: string[];
    excluded: boolean;
  }[];
  time_range?: {
    starts_at: string;
    ends_at: string;
    timezone: string;
    source: string;
  } | null;
  camera_scope?: {
    included_camera_ids: string[];
    excluded_camera_ids: string[];
    basis: string;
  };
  topology_aware?: boolean;
  clarifications?: string[];
  limitations?: string[];
  warnings?: string[];
  topology_revision?: number;
  statistic?: string | null;
};
type ConversationTurn = { role: "user" | "assistant"; prompt: string };
type Statistic = {
  name: string;
  unit: string;
  total_tracklets: number;
  completed_tracking_segments: number;
  by_camera: {
    camera_id: string;
    camera: string;
    tracklets: number;
    completed_tracking_segments: number;
  }[];
  leaders: {
    camera_id: string;
    camera: string;
    tracklets: number;
    completed_tracking_segments: number;
  }[];
  coverage: {
    camera_id: string;
    covered_seconds: number;
    missing_seconds: number;
  }[];
  limitations: string[];
};
type Result = {
  status: string;
  interpretation: Interpretation;
  processing: null | {
    plan_id?: string;
    expires_at?: string;
    segment_count?: number;
    coverage?: {
      camera_id: string;
      covered_seconds: number;
      missing_seconds: number;
    }[];
    work_counts?: Record<string, number>;
    estimate?: { new_work_seconds: number; baseline_stages: string[] };
  };
  coverage?: {
    camera_id: string;
    covered_seconds: number;
    missing_seconds: number;
  }[];
  unavailable_recordings?: unknown[];
  execution_available?: boolean;
  message?: string;
  statistic?: Statistic;
  conversation?: ConversationTurn[];
  context_plan_id?: string;
};
type Match = {
  revision_id: string;
  recording_start: string;
  recording_end: string;
  track_id: string;
  track_key: string;
  media_id: string;
  camera: string;
  observed_at: string;
  similarity: number;
  evidence: { box?: number[]; confidence?: number };
  appearance_group?: string;
  topology_group?: string;
};
type AssociationPair = {
  camera_a: string;
  camera_b: string;
  appearance_similarity: number;
  appearance_score: number;
  topology_score: number | null;
  score_delta: number | null;
  reason: string;
  timing_used: boolean;
  appearance_linked: boolean;
  topology_linked: boolean;
};
type AssociationSummary = {
  topology_revision: number;
  topology_configured: boolean;
  candidate_pairs: AssociationPair[];
  appearance_links: number;
  topology_links: number;
  changed_pairs: number;
};
type SearchResults = {
  status: string;
  progress?: {
    total: number;
    complete: number;
    queued: number;
    leased: number;
    failed: number;
    blocked: number;
  };
  coverage?: {
    camera_id: string;
    covered_seconds: number;
    missing_seconds: number;
  }[];
  results: Match[];
  association?: AssociationSummary;
  ranking?: string;
};
const api = async <T,>(
  path: string,
  method = "GET",
  body?: object,
): Promise<T> => {
  const response = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok)
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : `Request failed (${response.status})`,
    );
  return data as T;
};
const stamp = (value?: string) =>
  value ? new Date(value).toLocaleString() : "Not resolved";
const localInput = (value?: string) => {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 19);
};

function ProcessingEstimate({
  plan,
}: {
  plan: NonNullable<Result["processing"]>;
}) {
  const counts = plan.work_counts;
  const estimate = plan.estimate;
  if (!counts || !estimate) return null;
  const seconds = estimate.new_work_seconds;
  const duration =
    seconds < 60
      ? Math.max(1, Math.ceil(seconds)) + " sec"
      : seconds < 3600
        ? Math.ceil(seconds / 60) + " min"
        : (seconds / 3600).toFixed(1) + " hours";
  return (
    <div className="plan-scale">
      <strong>
        {!plan.segment_count
          ? "No footage to process"
          : counts.to_queue
            ? "About " + duration + " of new processing"
            : counts.shared
              ? "Waiting for existing jobs"
              : "Ready to search cached footage"}
      </strong>
      <p>
        {plan.segment_count} segments · {counts.cached} cached jobs ·{" "}
        {counts.shared} shared · {counts.to_queue} new
      </p>
      {counts.to_queue > 0 && (
        <small>
          Based on{" "}
          {estimate.baseline_stages.length
            ? "SCOUT CPU reference timings where local history is missing"
            : "recent processing times at this site"}{" "}
          for one worker. Queue delays, shared jobs and result retrieval can add
          time.
        </small>
      )}
    </div>
  );
}

export function SearchPlan({
  initial,
  resume,
}: {
  initial: string;
  resume: string;
}) {
  const [sites, setSites] = useState<Site[]>([]);
  const siteId = initial;
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [locations, setLocations] = useState<Location[]>([]);
  const [capabilities, setCapabilities] = useState<Capability[]>([]);
  const [prompt, setPrompt] = useState("");
  const [followUp, setFollowUp] = useState("");
  const [result, setResult] = useState<Result>();
  const [selected, setSelected] = useState<string[]>([]);
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [requestId, setRequestId] = useState(resume);
  const [reviewTitle, title] = useState("");
  const [phase, setPhase] = useState("");
  const [refreshId, refreshNow] = useState(0);
  const [issues, setIssues] = useState<string[]>([]);
  async function control(action: string) {
    setBusy(true);
    try {
      await api(
        "/v2/sites/" + siteId + "/work-requests/" + requestId + "/" + action,
        "POST",
      );
      refreshNow((n) => n + 1);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  const [searchResults, setSearchResults] = useState<SearchResults>();
  const site = sites.find((item) => item.id === siteId);
  const plannedIds =
    result?.interpretation.camera_scope?.included_camera_ids ?? [];
  const scopeChanged =
    selected.length !== plannedIds.length ||
    selected.some((id) => !plannedIds.includes(id)) ||
    start !== localInput(result?.interpretation.time_range?.starts_at) ||
    end !== localInput(result?.interpretation.time_range?.ends_at);
  const cameraNames = useMemo(
    () => new Map(cameras.map((item) => [item.id, item.name])),
    [cameras],
  );

  useEffect(() => {
    api<Site[]>("/v2/sites")
      .then((items) => {
        setSites(items);
      })
      .catch((reason) => setError(String(reason)));
  }, []);
  useEffect(() => {
    if (!siteId) return;
    Promise.all([
      api<{ cameras: Camera[]; locations: Location[] }>(`/v2/sites/${siteId}`),
      api<{ edges: unknown[]; revision: number }>(
        `/v2/sites/${siteId}/topology`,
      ),
      api<{ capabilities: Capability[] }>(
        `/v2/sites/${siteId}/search-plans/capabilities`,
      ),
    ])
      .then(([registry, , capabilityResponse]) => {
        setCameras(registry.cameras);
        setLocations(registry.locations);
        setCapabilities(capabilityResponse.capabilities);
      })
      .catch((reason) => setError(String(reason)));
  }, [siteId]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!siteId) return;
    setBusy(true);
    setError("");
    setResult(undefined);
    setRequestId("");
    history.replaceState(null, "", "?site=" + siteId);
    setSearchResults(undefined);
    try {
      const value = await api<Result>(
        `/v2/sites/${siteId}/search-plans`,
        "POST",
        { prompt },
      );
      setResult(value);
      const scope =
        value.interpretation.camera_scope?.included_camera_ids ?? [];
      setSelected(scope);
      setStart(localInput(value.interpretation.time_range?.starts_at));
      setEnd(localInput(value.interpretation.time_range?.ends_at));
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
    }
  }
  async function revise() {
    if (!siteId || !result?.processing?.plan_id || !start || !end) return;
    setBusy(true);
    setError("");
    setRequestId("");
    history.replaceState(null, "", "?site=" + siteId);
    setSearchResults(undefined);
    try {
      const value = await api<Result>(
        `/v2/sites/${siteId}/search-plans/${result.processing.plan_id}/scope`,
        "POST",
        {
          camera_ids: selected,
          starts_at: new Date(start).toISOString(),
          ends_at: new Date(end).toISOString(),
        },
      );
      setResult(value);
      setStart(localInput(value.interpretation.time_range?.starts_at) || start);
      setEnd(localInput(value.interpretation.time_range?.ends_at) || end);
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
    }
  }
  async function refine(event: FormEvent) {
    event.preventDefault();
    const plan = result?.processing?.plan_id ?? result?.context_plan_id;
    if (!siteId || !plan || !followUp.trim()) return;
    setBusy(true);
    setError("");
    setRequestId("");
    history.replaceState(null, "", "?site=" + siteId);
    setSearchResults(undefined);
    try {
      const value = await api<Result>(
        `/v2/sites/${siteId}/search-plans/${plan}/follow-up`,
        "POST",
        { prompt: followUp },
      );
      setResult(value);
      setFollowUp("");
      setSelected(value.interpretation.camera_scope?.included_camera_ids ?? []);
      setStart(localInput(value.interpretation.time_range?.starts_at));
      setEnd(localInput(value.interpretation.time_range?.ends_at));
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
    }
  }
  async function startSearch() {
    const plan = result?.processing?.plan_id;
    if (!siteId || !plan) return;
    setBusy(true);
    setError("");
    setSearchResults(undefined);
    try {
      const response = await fetch(
        `/v2/sites/${siteId}/search-plans/${plan}/submit`,
        {
          method: "POST",
          headers: { "Idempotency-Key": crypto.randomUUID() },
        },
      );
      const data = await response.json().catch(() => ({}));
      if (!response.ok)
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : `Search could not start (${response.status})`,
        );
      setRequestId(data.id);
      history.replaceState(null, "", "?site=" + siteId + "&request=" + data.id);
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    if (!siteId || !requestId) return;
    let stopped = false;
    let active = false;
    let finished = false;
    let previous = 0;
    setPhase("");
    setIssues([]);
    setError("");
    async function refresh() {
      if (active || stopped || finished) return;
      active = true;
      try {
        const status = await api<{
          prompt: string;
          status: string;
          evicted: number;
          work_issues: { stage: string; state: string }[];
          work: SearchResults["progress"];
        }>(`/v2/sites/${siteId}/work-requests/${requestId}`);
        if (stopped) return;
        const counts = status.work;
        title(status.prompt);
        setPhase(status.evicted ? "expired" : status.status);
        setIssues(status.work_issues.map((i) => i.stage + " " + i.state));
        if (status.evicted || ["paused", "cancelled"].includes(status.status)) {
          finished = true;
          setSearchResults(undefined);
          return;
        }
        if (!counts) return;
        if (counts.queued + counts.leased > 0) {
          setSearchResults((old) => ({
            ...old,
            status: "processing",
            progress: counts,
            results: old?.results ?? [],
          }));
          if (counts.complete <= previous) return;
        }
        const completed = await api<SearchResults>(
          `/v2/sites/${siteId}/search-requests/${requestId}/results`,
        );
        if (!stopped) {
          previous = counts.complete;
          setError("");
          setSearchResults(completed);
          if (completed.status !== "processing") finished = true;
        }
      } catch (reason) {
        if (!stopped) setError(String(reason));
      } finally {
        active = false;
      }
    }
    void refresh();
    const timer = window.setInterval(() => void refresh(), 2500);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [siteId, requestId, refreshId]);

  return (
    <main className="search-plan-page">
      <header className="search-plan-header">
        <a href={"/?site=" + siteId}>
          {" "}
          <ArrowLeft size={17} /> Cameras
        </a>
        <span>V2 · On demand</span>
      </header>
      <section className="search-plan-intro">
        <div className="search-plan-icon">
          <Search />
        </div>
        <div>
          <p className="eyebrow">ARCHIVE INVESTIGATION</p>
          <h1>Search camera archive</h1>
          <p>
            Describe a person and a time. Scout searches the registered archive
            locally and shows matching observations.
          </p>
        </div>
      </section>
      <form className="prompt-form" onSubmit={submit}>
        <label htmlFor="prompt">What are you looking for?</label>
        <textarea
          id="prompt"
          required
          maxLength={2000}
          value={prompt}
          onChange={(event) => setPrompt(event.target.value)}
          placeholder="A person in a red jacket near the east entrance yesterday between 9 AM and 11 AM"
        />
        <button className="plan-button" disabled={busy || !siteId}>
          <Search size={17} />
          {busy ? "Preparing review…" : "Plan this search"}
        </button>
        <small>
          Video stays in the configured archive. This step reads its catalogue
          and plans only the requested interval.
        </small>
        <details className="capability-list">
          <summary>Available search capabilities</summary>
          <div>
            {capabilities.map((capability) => (
              <p key={capability.intent}>
                <strong>{capability.intent.replaceAll("_", " ")}</strong>
                <span>
                  {capability.state === "available"
                    ? capability.evidence
                    : capability.reason}
                </span>
              </p>
            ))}
          </div>
        </details>
      </form>
      {error && (
        <p role="alert" className="search-error">
          {error}
        </p>
      )}
      {result && (
        <section className="plan-result" aria-live="polite">
          <div className="result-title">
            <div>
              <p className="eyebrow">PROPOSED SEARCH</p>
              <h2>{result.status.replaceAll("_", " ")}</h2>
            </div>
            <span className="status-pill">
              {result.interpretation.intent?.replaceAll("_", " ") ??
                "needs clarification"}
            </span>
          </div>
          {result.interpretation.clarifications?.map((item) => (
            <p className="plan-note" key={item}>
              {item}
            </p>
          ))}
          {result.interpretation.limitations?.map((item) => (
            <p className="plan-note limitation" key={item}>
              {item}
            </p>
          ))}
          {result.interpretation.warnings?.map((item) => (
            <p className="plan-note warning" key={item}>
              {item}
            </p>
          ))}
          {result.conversation && result.conversation.length > 0 && (
            <div className="conversation-history">
              <h3>Search conversation</h3>
              {result.conversation.map((turn, index) => (
                <p className={turn.role} key={`${index}-${turn.prompt}`}>
                  <strong>{turn.role === "user" ? "You" : "Scout"}</strong>
                  <span>{turn.prompt}</span>
                </p>
              ))}
            </div>
          )}
          {result.statistic && (
            <div className="coverage-summary">
              <h3>Observed person tracklets</h3>
              <p>
                <strong>{result.statistic.total_tracklets}</strong>
                <span>
                  {result.statistic.unit} across{" "}
                  {result.statistic.completed_tracking_segments} completed
                  tracking segment(s)
                </span>
              </p>
              {result.statistic.leaders.length > 0 && (
                <p>
                  <strong>
                    {result.statistic.leaders.length === 1
                      ? "Most observed tracklets"
                      : "Tied for most observed tracklets"}
                  </strong>
                  <span>
                    {result.statistic.leaders
                      .map((item) => `${item.camera} (${item.tracklets})`)
                      .join(" · ")}
                  </span>
                </p>
              )}
              {result.status === "insufficient_index" && (
                <p className="plan-note warning">
                  No completed tracking data covers this scope yet, so this is
                  not a zero-person result. Run a person search for this period
                  first.
                </p>
              )}
              {result.statistic.by_camera.map((item) => (
                <p key={item.camera_id}>
                  <strong>{item.camera}</strong>
                  <span>
                    {item.tracklets} tracklets ·{" "}
                    {item.completed_tracking_segments} processed segment(s)
                  </span>
                </p>
              ))}
              {result.statistic.coverage.map((item) => (
                <p key={`coverage-${item.camera_id}`}>
                  <strong>
                    {cameraNames.get(item.camera_id) ?? item.camera_id} coverage
                  </strong>
                  <span>
                    {item.covered_seconds} sec covered · {item.missing_seconds}{" "}
                    sec missing
                  </span>
                </p>
              ))}
              {result.statistic.limitations.map((item) => (
                <p className="plan-note warning" key={item}>
                  {item}
                </p>
              ))}
            </div>
          )}
          {result.interpretation.status === "ready" && (
            <>
              <div className="interpretation-grid">
                <article>
                  <span>Person attributes</span>
                  <strong>
                    {[
                      ...(result.interpretation.attributes?.colors ?? []),
                      ...(result.interpretation.attributes?.clothing ?? []),
                    ].join(", ") || "No appearance details specified"}
                  </strong>
                </article>
                <article>
                  <span>Recognized places</span>
                  <strong>
                    {result.interpretation.location
                      ?.map((item) => `${item.relation} ${item.name}`)
                      .join(" · ") || "All registered camera locations"}
                  </strong>
                </article>
                <article>
                  <span>Topology</span>
                  <strong>
                    {result.interpretation.topology_aware
                      ? `Applied · revision ${result.interpretation.topology_revision}`
                      : "No location constraint"}
                  </strong>
                </article>
                <article>
                  <span>
                    Time · {Intl.DateTimeFormat().resolvedOptions().timeZone}
                  </span>
                  <strong>
                    {stamp(result.interpretation.time_range?.starts_at)} –{" "}
                    {stamp(result.interpretation.time_range?.ends_at)}
                  </strong>
                </article>
              </div>
              {result.interpretation.camera_scope &&
                result.interpretation.intent !== "coverage_query" && (
                  <div className="scope-editor">
                    <div className="scope-heading">
                      <h3>Review camera and time scope</h3>
                      <span>{selected.length} camera(s)</span>
                    </div>
                    {result.processing &&
                      (scopeChanged ? (
                        <p className="plan-note">
                          Save the edited scope to refresh coverage and
                          processing time.
                        </p>
                      ) : (
                        <ProcessingEstimate plan={result.processing} />
                      ))}
                    <div className="camera-checks">
                      {cameras.map((camera) => (
                        <label key={camera.id}>
                          <input
                            type="checkbox"
                            checked={selected.includes(camera.id)}
                            onChange={(event) =>
                              setSelected((current) =>
                                event.target.checked
                                  ? [...current, camera.id]
                                  : current.filter((id) => id !== camera.id),
                              )
                            }
                          />
                          {camera.name}
                          <small>
                            {locations.find(
                              (item) => item.id === camera.location_id,
                            )?.name ?? "No location"}
                          </small>
                        </label>
                      ))}
                    </div>
                    <small>
                      Editing in{" "}
                      {Intl.DateTimeFormat().resolvedOptions().timeZone}
                    </small>
                    <div className="time-edit">
                      <label>
                        Start
                        <input
                          type="datetime-local"
                          step="1"
                          value={start}
                          onChange={(event) => setStart(event.target.value)}
                        />
                      </label>
                      <label>
                        End
                        <input
                          type="datetime-local"
                          step="1"
                          value={end}
                          onChange={(event) => setEnd(event.target.value)}
                        />
                      </label>
                    </div>
                    <button
                      className="revise-button"
                      disabled={
                        busy || !selected.length || !result.processing?.plan_id
                      }
                      onClick={revise}
                    >
                      <SlidersHorizontal size={16} />
                      Save reviewed scope
                    </button>
                  </div>
                )}
              <div className="coverage-summary">
                <h3>Archive coverage</h3>
                {(result.processing?.coverage ?? result.coverage ?? [])
                  .length ? (
                  (result.processing?.coverage ?? result.coverage ?? []).map(
                    (item) => (
                      <p key={item.camera_id}>
                        <strong>
                          {cameraNames.get(item.camera_id) ?? item.camera_id}
                        </strong>
                        <span>
                          {item.covered_seconds} sec covered ·{" "}
                          {item.missing_seconds} sec missing
                        </span>
                      </p>
                    ),
                  )
                ) : (
                  <p>
                    No recording rows cover this proposed period. Confirm
                    archive discovery and camera channel mapping in Camera
                    registry.
                  </p>
                )}
              </div>
              {result.message && (
                <p className="execution-note">{result.message}</p>
              )}
              {result.processing?.plan_id && (
                <button
                  className="plan-button start-search"
                  disabled={
                    busy ||
                    result.processing.segment_count === 0 ||
                    scopeChanged ||
                    Boolean(requestId)
                  }
                  onClick={startSearch}
                >
                  <Search size={17} />
                  {requestId ? "Search submitted" : "Start archive search"}
                </button>
              )}
            </>
          )}
          {(result.processing?.plan_id || result.context_plan_id) && (
            <form className="follow-up-form" onSubmit={refine}>
              <label htmlFor="follow-up">Refine this plan</label>
              <textarea
                id="follow-up"
                value={followUp}
                onChange={(event) => setFollowUp(event.target.value)}
                maxLength={2000}
                placeholder="Also include East Wing, or show the earliest 5"
              />
              <button
                className="revise-button"
                disabled={busy || !followUp.trim()}
              >
                Apply follow-up and review new scope
              </button>
              <small>
                Follow-ups inherit the prior time and camera scope when you
                leave them unchanged. Each creates a new plan for review.
              </small>
            </form>
          )}
          {result.status === "coverage_report" && (
            <div className="coverage-summary">
              <h3>Registered archive coverage</h3>
              <p>
                This checks catalogue records. It cannot confirm whether a
                physical camera was powered on.
              </p>
              {(result.coverage ?? []).length ? (
                result.coverage?.map((item) => (
                  <p key={item.camera_id}>
                    <strong>
                      {cameraNames.get(item.camera_id) ?? item.camera_id}
                    </strong>
                    <span>
                      {item.covered_seconds} sec covered ·{" "}
                      {item.missing_seconds} sec missing
                    </span>
                  </p>
                ))
              ) : (
                <p>No camera coverage rows were found for this period.</p>
              )}
            </div>
          )}
        </section>
      )}
      {requestId && (
        <section className="plan-result live-results" aria-live="polite">
          <div className="result-title">
            <div>
              <p className="eyebrow">ARCHIVE SEARCH</p>
              <h2>
                {(searchResults?.status ?? phase).replaceAll("_", " ") ||
                  "queued"}
              </h2>
            </div>
            <span className="status-pill">On demand</span>
          </div>
          <p>{reviewTitle}</p>
          {reviewTitle && (
            <button
              className="watch"
              onClick={() => {
                setPrompt(reviewTitle);
                document.getElementById("prompt")?.focus();
              }}
            >
              Use this prompt again
            </button>
          )}
          <div className="line">
            {phase === "paused" && (
              <button
                className="watch"
                disabled={busy}
                onClick={() => control("resume")}
              >
                Resume
              </button>
            )}
            {searchResults?.status === "processing" && (
              <button
                className="watch"
                disabled={busy}
                onClick={() => control("pause")}
              >
                Pause
              </button>
            )}
            {(phase === "paused" || searchResults?.status === "processing") && (
              <button disabled={busy} onClick={() => control("cancel")}>
                Cancel search
              </button>
            )}
          </div>
          {phase === "expired" && (
            <p>Cached analysis expired. Plan a new search to rebuild it.</p>
          )}
          {issues.length > 0 && (
            <p role="alert">
              {issues.slice(0, 6).join(", ")}. Check the mapped source in Setup.
            </p>
          )}
          {searchResults?.coverage
            ?.filter((c) => c.missing_seconds > 0)
            .map((c) => (
              <p key={c.camera_id}>
                {cameraNames.get(c.camera_id)} has {c.missing_seconds} seconds
                missing.
              </p>
            ))}
          {searchResults?.status === "processing" && (
            <p>
              Preliminary results can change. Processing{" "}
              {searchResults.progress?.complete ?? 0} of{" "}
              {searchResults.progress?.total ?? 0} feature jobs. This can take a
              few minutes on CPU. Keep the local worker running.
            </p>
          )}
          {searchResults?.progress &&
            (searchResults.progress.failed > 0 ||
              searchResults.progress.blocked > 0) && (
              <p className="plan-note warning">
                Some archive segments could not be indexed. Results may be
                incomplete.
              </p>
            )}
          {searchResults &&
            Array.from(
              new Set(
                searchResults.results
                  .map((m) => m.topology_group)
                  .filter(Boolean),
              ),
            ).map((group) => {
              const journey = searchResults.results
                .filter((m) => m.topology_group === group)
                .sort(
                  (a, b) =>
                    Date.parse(a.observed_at) - Date.parse(b.observed_at),
                );
              return new Set(journey.map((m) => m.camera)).size > 1 ? (
                <details key={group} className="panel">
                  <summary>
                    Possible journey {group?.slice(-6)} /{" "}
                    {journey.map((m) => m.camera).join(" to ")}
                  </summary>
                  {journey.map((m) => (
                    <a key={m.media_id} href={"#hit-" + m.media_id}>
                      {m.camera} {stamp(m.observed_at)}
                    </a>
                  ))}
                </details>
              ) : null;
            })}
          {searchResults?.association && (
            <details>
              <summary>Compare topology and appearance</summary>
              <div className="association-summary">
                <div>
                  <strong>Appearance-only vs topology-aware</strong>
                  <span>
                    Topology revision{" "}
                    {searchResults.association.topology_revision}
                  </span>
                </div>
                <p>
                  {searchResults.association.appearance_links} appearance links
                  · {searchResults.association.topology_links} topology-aware
                  links · {searchResults.association.changed_pairs} changed
                  pair(s)
                </p>
                {!searchResults.association.topology_configured && (
                  <p className="plan-note warning">
                    No camera relationships are configured for this site.
                    Unknown routes are treated as neutral, so topology does not
                    change these associations. Configure routes in Camera
                    registry to compare them.
                  </p>
                )}
                {searchResults.association.candidate_pairs
                  .slice(0, 8)
                  .map((pair, index) => (
                    <article
                      className="association-pair"
                      key={`${pair.camera_a}-${pair.camera_b}-${index}`}
                    >
                      <span>
                        {pair.camera_a} → {pair.camera_b}
                      </span>
                      <span>
                        Appearance {pair.appearance_similarity.toFixed(3)}
                      </span>
                      <span>
                        Topology{" "}
                        {pair.topology_score?.toFixed(3) ?? "not scored"}
                      </span>
                      <small>
                        {pair.reason}
                        {pair.timing_used
                          ? " · timing prior used"
                          : " · timing neutral"}
                      </small>
                    </article>
                  ))}
              </div>
            </details>
          )}
          {searchResults?.status !== "processing" &&
            searchResults?.results.length === 0 && (
              <p>
                No matching person observations were returned from the indexed
                scope. Check coverage gaps and processing status.
              </p>
            )}
          {searchResults?.results.map((match) => (
            <article
              id={"hit-" + match.media_id}
              className="match-card"
              key={match.media_id}
            >
              <img
                src={`/v2/sites/${siteId}/search-requests/${requestId}/results/${match.media_id}/image`}
                alt={`Person crop from ${match.camera}`}
                loading="lazy"
              />
              <div>
                <strong>{match.camera}</strong>
                <Watch
                  site={siteId}
                  id={match.revision_id}
                  start={match.recording_start}
                  end={match.recording_end}
                  at={match.observed_at}
                  label={match.camera}
                  zone={site?.timezone || "UTC"}
                />
                <span>{stamp(match.observed_at)}</span>
                <span>Cosine similarity {match.similarity.toFixed(3)}</span>
                <span>
                  Detection confidence{" "}
                  {(match.evidence.confidence ?? 0).toFixed(2)}
                </span>
                <span>
                  Appearance group{" "}
                  {match.appearance_group?.slice(-6) ?? "unavailable"} ·
                  Topology group{" "}
                  {match.topology_group?.slice(-6) ?? "unavailable"}
                </span>
              </div>
            </article>
          ))}
          {searchResults?.ranking && <small>{searchResults.ranking}</small>}
        </section>
      )}
      <footer className="search-plan-footer">
        Searches process only the reviewed archive scope.{" "}
        <a href={"/registry?site=" + siteId}>Open camera registry</a>
      </footer>
    </main>
  );
}
