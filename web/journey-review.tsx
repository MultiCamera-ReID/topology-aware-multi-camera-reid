import { useEffect, useState, type FormEvent } from "react";
import { Watch } from "./archive";
import { JourneyReport } from "./archive-journey-report";
import "./journey-review.css";

export type JourneyEvidence = {
  camera_id?: string;
  track_id: string;
  media_id: string;
  camera: string;
  observed_at: string;
  revision_id: string;
  recording_start: string;
  recording_end: string;
};

type Candidate = JourneyEvidence & {
  similarity: number;
  topology_reason: string;
  timing_used: boolean;
};
type JourneyScope = {
  camera_ids: string[];
  starts_at: string;
  ends_at: string;
};
type Coverage = {
  camera_id: string;
  covered_seconds: number;
  missing_seconds: number;
  index_gaps?: { starts_at: string; ends_at: string; reason: string }[];
};
type Proposal = {
  id: string | null;
  expires_at: string | null;
  can_execute: boolean;
  source_conflicts: unknown[];
  scope: JourneyScope;
  coverage: Coverage[];
};
type SavedJourney = {
  id: string;
  reference: JourneyEvidence;
  expires_at: string;
};
type Evaluation = {
  id: string;
  result: JourneyResult;
  decisions: Record<string, Verdict>;
  version: number;
  expires_at: string;
  reviewed_at: string | null;
  timezone: string;
};
type JourneyResult = {
  reference: JourneyEvidence;
  appearance_model: string;
  layout: Record<string, { x: number; y: number }>;
  topology_revision: number;
  compatible_track_count: number;
  reranked_count: number;
  scope: JourneyScope;
  coverage: Coverage[];
  candidates: Candidate[];
};
type Verdict = "accepted" | "rejected";
const reasons: Record<string, string> = {
  appearance_only: "Appearance similarity",
  same_camera: "Another track on the same camera",
  unknown_route: "No configured transition",
  unknown_travel_time: "Connected cameras with unknown travel time",
  adjacency: "Connected cameras",
  travel_prior: "Configured travel time considered",
  shared_visibility: "Overlapping camera views",
};

async function journeyApi<T>(
  url: string,
  method = "GET",
  body?: object,
): Promise<T> {
  const response = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok)
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : "Check the journey scope and try again.",
    );
  return data as T;
}
const local = (value: string, timeZone: string) =>
  new Date(value)
    .toLocaleString("sv-SE", { timeZone, hour12: false })
    .replace(" ", "T");

export function SavedJourneys({
  site,
  request,
  reload,
  open,
}: {
  site: string;
  request: string;
  reload: number;
  open: (item: SavedJourney) => void;
}) {
  const [rows, setRows] = useState<SavedJourney[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    let current = true;
    setError("");
    setRows([]);
    journeyApi<SavedJourney[]>(
      `/v2/sites/${site}/search-requests/${request}/journeys`,
    )
      .then((value) => {
        if (current) setRows(value);
      })
      .catch((reason) => {
        if (current) setError(String(reason));
      });
    return () => {
      current = false;
    };
  }, [site, request, reload]);
  if (error) return <p role="status">{error}</p>;
  return rows.length ? (
    <section className="journey-scope" aria-label="Saved journeys">
      <h4>Saved journeys</h4>
      {rows.map((item) => (
        <button key={item.id} className="watch" onClick={() => open(item)}>
          Open journey ? {item.reference.camera} ?{" "}
          {item.reference.observed_at.slice(0, 10)}
        </button>
      ))}
    </section>
  ) : null;
}

export function JourneyReview({
  panelId,
  site,
  request,
  reference,
  zone,
  cameraNames,
  originalScope,
  savedId,
  onSaved,
  unlock,
}: {
  panelId: string;
  site: string;
  request: string;
  reference: JourneyEvidence;
  zone: string;
  cameraNames: Map<string, string>;
  originalScope?: JourneyScope;
  savedId?: string;
  onSaved: (journeyId: string) => void;
  unlock: () => void;
}) {
  const root = `/v2/sites/${site}/search-requests/${request}`;
  const [start, setStart] = useState(() =>
    originalScope ? local(originalScope.starts_at, zone) : "",
  );
  const [end, setEnd] = useState(() =>
    originalScope ? local(originalScope.ends_at, zone) : "",
  );
  const [cameraIds, setCameraIds] = useState<string[]>(
    originalScope?.camera_ids ?? [],
  );
  const [proposal, setProposal] = useState<Proposal>();
  const [current, setCurrent] = useState<Evaluation>();
  const [verdicts, setVerdicts] = useState<Record<string, Verdict>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [showReport, setShowReport] = useState(false);
  const [message, setMessage] = useState("");
  const timeZone = current?.timezone ?? zone;
  const result = current?.result;
  const anchor = result?.reference ?? reference;
  const stamp = (value: string) =>
    new Date(value).toLocaleString(undefined, {
      timeZone,
      timeZoneName: "short",
    });

  useEffect(() => {
    if (!savedId) return;
    let active = true;
    setBusy(true);
    journeyApi<Evaluation>(root + "/journeys/" + savedId)
      .then((row) => {
        if (!active) return;
        setCurrent(row);
        setVerdicts(row.decisions);
        setStart(local(row.result.scope.starts_at, zone));
        setEnd(local(row.result.scope.ends_at, zone));
        setCameraIds(row.result.scope.camera_ids);
      })
      .catch((reason) => {
        if (active) setError(String(reason));
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, [root, savedId, zone]);

  async function act(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await task();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }

  function preview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setProposal(undefined);
    void act(async () =>
      setProposal(
        await journeyApi<Proposal>(root + "/journey-plans", "POST", {
          media_id: reference.media_id,
          camera_ids: cameraIds,
          window: { start, end, timezone: zone },
        }),
      ),
    );
  }

  function find() {
    if (!proposal?.id) return;
    const id = proposal.id;
    void act(async () => {
      const row = await journeyApi<Evaluation>(
        root + "/journeys/" + id + "/evaluate",
        "POST",
      );
      setCurrent(row);
      setVerdicts(row.decisions);
      setProposal(undefined);
    });
  }

  function save() {
    if (!current) return;
    void act(async () => {
      const row = await journeyApi<Evaluation>(
        root + "/journeys/" + current.id + "/review",
        "PUT",
        {
          version: current.version,
          decisions: verdicts,
        },
      );
      setCurrent(row);
      setMessage("Journey saved until " + stamp(row.expires_at) + ".");
      onSaved(row.id);
    });
  }

  const visits = result
    ? [
        anchor,
        ...result.candidates.filter(
          (item) => verdicts[item.track_id] === "accepted",
        ),
      ].sort((a, b) => Date.parse(a.observed_at) - Date.parse(b.observed_at))
    : [];

  function evidence(item: JourneyEvidence) {
    const url = current
      ? `${root}/journeys/${current.id}/evidence/${item.media_id}`
      : `${root}/results/${item.media_id}/image`;
    return (
      <>
        <div className="journey-crop">
          <img
            key={url}
            src={url}
            alt={`Person crop from ${item.camera}`}
            loading="lazy"
            onError={(event) => {
              event.currentTarget.hidden = true;
            }}
          />
          <span>Image unavailable or expired</span>
        </div>
        <div>
          <strong>{item.camera}</strong>
          <span>{stamp(item.observed_at)}</span>
          <Watch
            site={site}
            id={item.revision_id}
            start={item.recording_start}
            end={item.recording_end}
            at={item.observed_at}
            label={item.camera}
            zone={timeZone}
          />
        </div>
      </>
    );
  }

  function coverage(rows: Coverage[]) {
    return (
      <ul>
        {rows.map((camera) => (
          <li key={camera.camera_id}>
            {cameraNames.get(camera.camera_id) ?? camera.camera_id} ?{" "}
            {Math.round(camera.covered_seconds)} s indexed
            {camera.missing_seconds > 0 && (
              <> ? {Math.round(camera.missing_seconds)} s missing</>
            )}
            {!!camera.index_gaps?.length && (
              <details>
                <summary>Coverage gaps</summary>
                <ul>
                  {camera.index_gaps.map((gap, index) => (
                    <li key={index}>
                      {stamp(gap.starts_at)} to {stamp(gap.ends_at)} ?{" "}
                      {gap.reason.replaceAll("_", " ")}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </li>
        ))}
      </ul>
    );
  }

  function toggle(track: string, verdict: Verdict) {
    setVerdicts((previous) => {
      const next = { ...previous };
      if (next[track] === verdict) delete next[track];
      else next[track] = verdict;
      return next;
    });
  }

  return (
    <section
      id={panelId}
      className="journey-review"
      aria-label="Person investigation"
      tabIndex={-1}
    >
      <header>
        <div>
          <h3>Locked sighting</h3>
          <p>
            Use this sighting to find possible visits in the indexed search
            scope.
          </p>
        </div>
        <button className="watch" onClick={unlock}>
          Unlock person
        </button>
      </header>
      <div className="journey-evidence">{evidence(anchor)}</div>
      <form onSubmit={preview}>
        <fieldset disabled={busy} className="journey-window">
          <legend>Investigation scope ? {zone}</legend>
          <label>
            Investigation start
            <input
              type="datetime-local"
              step="1"
              required
              value={start}
              onChange={(event) => {
                setStart(event.target.value);
                setProposal(undefined);
              }}
            />
          </label>
          <label>
            Investigation end
            <input
              type="datetime-local"
              step="1"
              required
              value={end}
              onChange={(event) => {
                setEnd(event.target.value);
                setProposal(undefined);
              }}
            />
          </label>
          <details>
            <summary>{cameraIds.length} selected cameras</summary>
            <button
              type="button"
              className="watch"
              onClick={() => {
                setCameraIds([...cameraNames.keys()]);
                setProposal(undefined);
              }}
            >
              Select all cameras
            </button>
            <div className="journey-camera-checks">
              {[...cameraNames].map(([id, name]) => (
                <label key={id}>
                  <input
                    type="checkbox"
                    checked={cameraIds.includes(id)}
                    onChange={(event) => {
                      setCameraIds((items) =>
                        event.target.checked
                          ? [...items, id]
                          : items.filter((item) => item !== id),
                      );
                      setProposal(undefined);
                    }}
                  />
                  {name}
                </label>
              ))}
            </div>
          </details>
          <button className="watch" disabled={!cameraIds.length}>
            Review indexed coverage
          </button>
        </fieldset>
      </form>
      {proposal && (
        <div className="journey-scope" aria-live="polite">
          <h4>Proposed investigation</h4>
          {coverage(proposal.coverage)}
          {!proposal.can_execute && (
            <p>
              {proposal.source_conflicts.length
                ? "Resolve overlapping recordings in Setup."
                : "No indexed footage in this scope."}
            </p>
          )}
          <button
            className="watch"
            disabled={busy || !proposal.can_execute}
            onClick={find}
          >
            {busy ? "Comparing saved tracks?" : "Find further sightings"}
          </button>
        </div>
      )}
      {error && (
        <p className="search-error" role="alert">
          {error}
        </p>
      )}
      {message && <p role="status">{message}</p>}
      {result && current && (
        <>
          <div className="journey-scope" aria-live="polite">
            <h4>Reviewed scope</h4>
            <p>
              {stamp(result.scope.starts_at)} to {stamp(result.scope.ends_at)} ?
              {result.topology_revision ? `Map revision ${result.topology_revision}` : "Map off"}
            </p>
            {coverage(result.coverage)}
            <p>
              Compared {result.compatible_track_count} eligible tracks. Ranked{" "}
              {result.reranked_count} by {result.topology_revision ? "appearance and camera relationships." : "appearance."}
              Review each candidate against the footage.
            </p>
          </div>
          <div className="journey-timeline">
            <h4>Reviewed timeline</h4>
            <ol>
              {visits.map((visit) => (
                <li key={visit.track_id}>
                  {visit.camera} · {stamp(visit.observed_at)}
                  {visit.track_id === anchor.track_id && " · Reference"}
                </li>
              ))}
            </ol>
            <p>
              Saved reviews are retained for 30 days. Images and recordings
              follow the site's storage rules and may expire sooner.
            </p>
            {current.reviewed_at && (
              <p>Review expires {stamp(current.expires_at)}.</p>
            )}
            <div className="journey-verdict">
              <button className="watch" disabled={busy} onClick={save}>
                Save reviewed journey
              </button>
              <button
                className="watch"
                disabled={busy}
                onClick={() => setShowReport(true)}
              >
                Export journey map
              </button>
            </div>
          </div>
          {showReport && (
            <JourneyReport
              id={current.id}
              zone={timeZone}
              scope={result.scope}
              visits={visits}
              referenceId={anchor.track_id}
              layout={result.layout}
              coverage={result.coverage.map((row) => ({
                ...row,
                camera: cameraNames.get(row.camera_id) ?? row.camera_id,
              }))}
              topologyRevision={result.topology_revision}
              model={result.appearance_model}
              reviewedAt={current.reviewed_at}
              dirty={
                JSON.stringify(verdicts) !== JSON.stringify(current.decisions)
              }
              close={() => setShowReport(false)}
            />
          )}
          <h4>Possible sightings</h4>
          {!result.candidates.length && (
            <p>
              The indexed scope returned no additional tracks with usable
              appearance evidence.
            </p>
          )}
          {result.candidates.map((item) => (
            <article className="journey-candidate" key={item.track_id}>
              <div className="journey-evidence">{evidence(item)}</div>
              <div>
                <p>Appearance similarity {item.similarity.toFixed(3)}</p>
                <p>
                  {reasons[item.topology_reason] ??
                    item.topology_reason.replaceAll("_", " ")}
                </p>
                <div className="journey-verdict">
                  <button
                    className="watch"
                    type="button"
                    aria-pressed={verdicts[item.track_id] === "accepted"}
                    onClick={() => toggle(item.track_id, "accepted")}
                  >
                    Accept sighting
                  </button>
                  <button
                    className="watch"
                    type="button"
                    aria-pressed={verdicts[item.track_id] === "rejected"}
                    onClick={() => toggle(item.track_id, "rejected")}
                  >
                    Reject sighting
                  </button>
                </div>
              </div>
            </article>
          ))}
        </>
      )}
    </section>
  );
}
