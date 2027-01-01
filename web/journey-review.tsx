import { useEffect, useRef, useState, type FormEvent } from "react";
import { Watch } from "./archive";
import { ArchiveJourneyMap } from "./archive-journey-map";
import { ArchiveJourneyClip } from "./archive-journey-clip";
import { chronological, hasRouteGap, type Gap } from "./archive-journey-route";
import { JourneyReport } from "./archive-journey-report";
import { CameraRoute, type Network } from "./camera-route";
import { batchSize, reviewBatch } from "./sighting-review";
import { formatSiteDateTime } from "./ui-format";
import { useWorkspaceActive } from "./workspace-active";
import "./journey-review.css";

export type JourneyEvidence = {
  gridNumber?: number;
  camera_id?: string;
  track_id: string;
  media_id: string;
  camera: string;
  location?: string | null;
  observed_at: string;
  revision_id: string;
  recording_start: string;
  recording_end: string;
};

type Candidate = JourneyEvidence & {
  similarity: number;
  topology_score?: number;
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
  index_gaps?: Gap[];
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
  display_map?: Network | null;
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
type Layer = "reviewed" | "possible" | "rejected";
type ReviewEdit = { track: string; previous?: Verdict; layer: Layer };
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

function EvidenceCrop({ url, camera }: { url: string; camera: string }) {
  const [status, setStatus] = useState<{ url: string; state: "loading" | "loaded" | "error"; size?: { w: number; h: number } }>({
    url,
    state: "loading",
  });
  const active = status.url === url ? status : { url, state: "loading" as const };
  const small = active.state === "loaded" && active.size && (active.size.w < 48 || active.size.h < 48);
  return (
    <div className="journey-crop">
      <img
        key={url}
        src={url}
        alt={`Person crop from ${camera}`}
        className={small ? "journey-crop-small" : undefined}
        hidden={active.state === "error"}
        style={active.state === "loading" ? { opacity: 0, position: "absolute", width: 1, height: 1, pointerEvents: "none" } : undefined}
        onLoad={(event) => {
          const img = event.currentTarget;
          setStatus({
            url,
            state: "loaded",
            size: { w: img.naturalWidth, h: img.naturalHeight },
          });
        }}
        onError={() => setStatus({ url, state: "error" })}
      />
      {active.state === "loading" && (
        <span className="journey-crop-status" role="status">Loading sighting image…</span>
      )}
      {active.state === "error" && (
        <span className="journey-crop-status error">Image unavailable or expired</span>
      )}
      {small && active.size && (
        <small className="journey-crop-small-note">Small crop ({active.size.w}&times;{active.size.h} px) — play footage to inspect</small>
      )}
    </div>
  );
}

export function SavedJourneys({
  site,
  request,
  reload,
  zone,
  open,
}: {
  site: string;
  request: string;
  reload: number;
  zone: string;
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
          Open journey · {item.reference.camera} ·{" "}
          {formatSiteDateTime(item.reference.observed_at, zone)}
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
  cameraLocations,
  originalScope,
  savedId,
  onSaved,
  onDirty,
  active,
  backToResults,
  unlock,
}: {
  panelId: string;
  site: string;
  request: string;
  reference: JourneyEvidence;
  zone: string;
  cameraNames: Map<string, string>;
  cameraLocations: Map<string, string>;
  originalScope?: JourneyScope;
  savedId?: string;
  onSaved: (journeyId: string) => void;
  onDirty: (dirty: boolean) => void;
  active: boolean;
  backToResults: (changeReference?: boolean) => void;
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
  const [minimum, setMinimum] = useState<number | null>(null);
  const [includeWeaker, setIncludeWeaker] = useState(false);
  const [shown, setShown] = useState(batchSize);
  const [compare, setCompare] = useState("");
  const [networkView, setNetworkView] = useState(false);
  const returnButton = useRef<HTMLButtonElement | null>(null);
  function filterBy(value: number | null) {
    setMinimum(value);
    setIncludeWeaker(false);
    setShown(batchSize);
  }
  useEffect(() => { filterBy(null); }, [current?.id]);
  const [verdicts, setVerdicts] = useState<Record<string, Verdict>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [showReport, setShowReport] = useState(false);
  const [chooseVersion, setChooseVersion] = useState(false);
  const [message, setMessage] = useState("");
  const [selectedId, setSelectedId] = useState(reference.track_id);
  const [layer, setLayer] = useState<Layer>("reviewed");
  const [mobileView, setMobileView] = useState<"map" | "timeline" | "footage">("map");
  const [edits, setEdits] = useState<ReviewEdit[]>([]);
  const currentId = useRef<string | undefined>(undefined);
  const timeline = useRef<HTMLOListElement>(null);
  const selectedRow = useRef<HTMLButtonElement>(null);
  const footage = useRef<HTMLElement>(null);
  const workspaceActive = useWorkspaceActive();
  const timeZone = current?.timezone ?? zone;
  const result = current?.result;
  const proposedStep = useRef<HTMLDivElement>(null);
  const reviewStep = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (proposal) proposedStep.current?.scrollIntoView({ block: "nearest" });
  }, [proposal]);
  const anchor = result?.reference ?? reference;
  const dirty = Boolean(current && (
    Object.keys(verdicts).length !== Object.keys(current.decisions).length ||
    Object.entries(verdicts).some(([track, verdict]) => verdict !== current.decisions[track])
  ));
  useEffect(() => onDirty(dirty), [dirty, onDirty]);
  useEffect(() => {
    if (!workspaceActive || !active) {
      setShowReport(false);
      setChooseVersion(false);
    }
  }, [workspaceActive, active]);
  const stamp = (value: string) => formatSiteDateTime(value, timeZone);

  useEffect(() => {
    if (!savedId || currentId.current === savedId) return;
    let active = true;
    setBusy(true);
    journeyApi<Evaluation>(root + "/journeys/" + savedId)
      .then((row) => {
        if (!active) return;
        currentId.current = row.id;
        setCurrent(row);
        setVerdicts(row.decisions);
        setEdits([]);
        setSelectedId(row.result.reference.track_id);
        setLayer("reviewed");
        setStart(local(row.result.scope.starts_at, row.timezone));
        setEnd(local(row.result.scope.ends_at, row.timezone));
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
  }, [root, savedId]);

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

  function previewScope(event: FormEvent<HTMLFormElement>) {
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
    if (dirty && !window.confirm("Start a new journey and discard unsaved review decisions?")) return;
    const id = proposal.id;
    void act(async () => {
      const row = await journeyApi<Evaluation>(
        root + "/journeys/" + id + "/evaluate",
        "POST",
      );
      currentId.current = row.id;
      setCurrent(row);
      setVerdicts(row.decisions);
      setEdits([]);
      setSelectedId(row.result.reference.track_id);
      setLayer("reviewed");
      setProposal(undefined);
      setMobileView("map");
      requestAnimationFrame(() => reviewStep.current?.scrollIntoView({ block: "nearest" }));
    });
  }

  function save(openReport = false) {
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
      setVerdicts(row.decisions);
      setMessage("Journey saved until " + stamp(row.expires_at) + ".");
      onSaved(row.id);
      setChooseVersion(false);
      if (openReport) setShowReport(true);
    });
  }

  function describe<T extends JourneyEvidence>(visit: T): T {
    return {
      ...visit,
      location: visit.location !== undefined ? visit.location :
        visit.camera_id ? cameraLocations.get(visit.camera_id) : undefined,
    };
  }
  const referenceVisit = describe(anchor);
  const candidates = (result?.candidates ?? []).map((row, i) => ({ ...describe(row), gridNumber: i + 1 }));
  const visits = chronological([
    referenceVisit,
    ...candidates.filter((item) => verdicts[item.track_id] === "accepted"),
  ]);
  const savedVisits = chronological([referenceVisit,
    ...candidates.filter(item => current?.decisions[item.track_id] === "accepted")]);
  const savedRejected = candidates.filter(item => current?.decisions[item.track_id] === "rejected").length;
  const batch = reviewBatch(candidates.filter(item => verdicts[item.track_id] !== "rejected"), {}, minimum, includeWeaker, shown);
  const preview = batch.visible.find(item => item.track_id === compare) ?? batch.visible[0];
  const pending = batch.visible.filter(item => !verdicts[item.track_id]);
  const possible = chronological(pending);
  const rejected = chronological(candidates.filter((item) => verdicts[item.track_id] === "rejected"));
  const rows = layer === "possible" ? possible : layer === "rejected" ? rejected : visits;
  const availableRows = rows.length ? rows : visits;
  const selected = availableRows.find((visit) => visit.track_id === selectedId) ?? availableRows[0];
  const number = visits.findIndex((visit) => visit.track_id === selected.track_id) + 1;
  const position = availableRows.findIndex((visit) => visit.track_id === selected.track_id);
  const selectedCandidate = candidates.find((item) => item.track_id === selected.track_id);
  const gaps = result?.coverage ?? [];
  const missingCameras = gaps.filter((item) => item.missing_seconds > 0).length;
  const missingLayout = visits.some((visit) => !result?.layout[visit.camera_id ?? visit.camera]);
  const cameraLabel = (id: string) => {
    const name = cameraNames.get(id) ?? id;
    const duplicateName = [...cameraNames.values()].filter((item) => item === name).length > 1;
    const location = cameraLocations.get(id);
    if (duplicateName) {
      return location ? `${name} (${location} · ${id.slice(0, 6)})` : `${name} (${id.slice(0, 6)})`;
    }
    return location ? `${name} · ${location}` : name;
  };
  useEffect(() => {
    const list = timeline.current;
    const row = selectedRow.current;
    if (!list?.clientHeight || !row) return;
    const bounds = list.getBoundingClientRect();
    const item = row.getBoundingClientRect();
    if (item.top < bounds.top) list.scrollBy(0, item.top - bounds.top);
    else if (item.bottom > bounds.bottom) list.scrollBy(0, item.bottom - bounds.bottom);
  }, [selected.track_id, mobileView]);

  function selectVisit(id: string, showFootage = false) {
    const list = visits.some((visit) => visit.track_id === id) ? "reviewed" :
      possible.some((visit) => visit.track_id === id) ? "possible" : "rejected";
    setLayer(list);
    setSelectedId(id);
    if (showFootage && window.matchMedia("(max-width: 740px)").matches) setMobileView("footage");
  }

  function inspect(id: string) {
    selectVisit(id, true);
    requestAnimationFrame(() => {
      footage.current?.focus({ preventScroll: true });
      footage.current?.scrollIntoView({ block: "center" });
    });
  }

  function evidence(item: JourneyEvidence, showPlayback = false) {
    const url = current
      ? `${root}/journeys/${current.id}/evidence/${item.media_id}`
      : `${root}/results/${item.media_id}/image`;
    return (
      <>
        <EvidenceCrop url={url} camera={item.camera} />
        <div>
          <strong>{item.camera_id ? cameraLabel(item.camera_id) : item.camera}</strong>
          <span>{item.location ?? "Location unassigned"}</span>
          <span>{stamp(item.observed_at)}</span>
          {showPlayback && <Watch
            site={site}
            id={item.revision_id}
            start={item.recording_start}
            end={item.recording_end}
            at={item.observed_at}
            label={item.camera}
            zone={timeZone}
          />}
        </div>
      </>
    );
  }

  function coverage(rows: Coverage[]) {
    return (
      <ul>
        {rows.map((camera) => (
          <li key={camera.camera_id}>
            {cameraLabel(camera.camera_id)} ·{" "}
            {Math.round(camera.covered_seconds)} s indexed
            {camera.missing_seconds > 0 && (
              <> · {Math.round(camera.missing_seconds)} s missing</>
            )}
            {!!camera.index_gaps?.length && (
              <details>
                <summary>Coverage gaps</summary>
                <ul>
                  {camera.index_gaps.map((gap, index) => (
                    <li key={index}>
                      {stamp(gap.starts_at)} to {stamp(gap.ends_at)} ·{" "}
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

  function decide(track: string, verdict?: Verdict) {
    if (verdict && verdicts[track] === verdict) return;
    setEdits((items) => [...items.slice(-49), { track, previous: verdicts[track], layer }]);
    setVerdicts((previous) => {
      const next = { ...previous };
      if (verdict) next[track] = verdict;
      else delete next[track];
      return next;
    });
    setSelectedId(track);
    setLayer(verdict === "accepted" ? "reviewed" : verdict === "rejected" ? "rejected" : "possible");
  }

  function undoDecision() {
    const edit = edits.at(-1);
    if (!edit) return;
    setVerdicts((previous) => {
      const next = { ...previous };
      if (edit.previous) next[edit.track] = edit.previous;
      else delete next[edit.track];
      return next;
    });
    setEdits(edits.slice(0, -1));
    setSelectedId(edit.track);
    setLayer(edit.layer);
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
          <h2>{savedId ? "Saved journey" : "Person journey"}</h2>
          <p role={savedId && !current && !error ? "status" : undefined}>{current
            ? `${visits.length} ${visits.length === 1 ? "visit" : "visits"} on the reviewed route`
            : savedId && !error
              ? "Loading saved journey…"
              : "Check the dates and cameras below, then select Review indexed coverage."}</p>
        </div>
        <div className="journey-controls">
          {current && <button className="watch journey-save" disabled={busy}
            onClick={() => {
              if (dirty || !current.reviewed_at) setChooseVersion(true);
              else setShowReport(true);
            }}>Print or export journey</button>}
          <button className="watch" onClick={() => backToResults()}>Back to results</button>
          <details className="reference-actions">
            <summary>Reference options</summary>
            <button className="watch" onClick={() => backToResults(true)}>Change person</button>
          <button className="watch" onClick={() => {
            if (!dirty || window.confirm("Unlock the reference and discard unsaved review decisions?")) unlock();
          }}>Unlock person</button>
          </details>
        </div>
      </header>
      {chooseVersion && current && <section className="journey-export-choice" aria-label="Choose a review to export">
        <p>{current.reviewed_at ? "Your latest decisions are unsaved." : "Save the review before exporting."}</p>
        <div className="journey-controls">
          <button className="watch journey-primary" disabled={busy} onClick={() => save(true)}>Save and preview</button>
          {current.reviewed_at && <button className="watch" disabled={busy} onClick={() => {
            setChooseVersion(false);
            setShowReport(true);
          }}>Preview last saved review</button>}
          <button className="watch" onClick={() => setChooseVersion(false)}>Cancel export</button>
        </div>
      </section>}
      <div className="journey-reference">
        <h3>Locked sighting</h3>
        <div className="journey-evidence">{evidence(referenceVisit, true)}</div>
      </div>
      <details className="journey-scope" open={result ? undefined : true}>
        <summary>Investigation scope · {zone}</summary>
        <form onSubmit={previewScope}>
        <fieldset disabled={busy} className="journey-window">
          <legend>Set investigation scope</legend>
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
                  {cameraLocations.has(id) ? cameraLabel(id) : name}
                </label>
              ))}
            </div>
          </details>
          <button className="watch journey-primary" disabled={!cameraIds.length}>
            Review indexed coverage
          </button>
        </fieldset>
        </form>
        {proposal && (
        <div ref={proposedStep} className="journey-scope" aria-live="polite">
          <h4>Proposed investigation</h4>
          {proposal.can_execute && <p>{proposal.coverage.length} cameras · {proposal.coverage.filter(row => row.missing_seconds > 0).length} with gaps. Compare the locked person with sightings in the available footage.</p>}
          {!proposal.can_execute && (
            <p>
              {proposal.source_conflicts.length
                ? "Resolve overlapping recordings in Setup."
                : "No indexed footage in this scope."}
            </p>
          )}
          <button
            className="watch journey-primary"
            disabled={busy || !proposal.can_execute}
            onClick={find}
          >
            {busy ? "Comparing saved tracks…" : "Find further sightings"}
          </button>
          <details open={!proposal.can_execute}>
            <summary>Check times and gaps by camera</summary>
            {coverage(proposal.coverage)}
          </details>
        </div>
        )}
      </details>
      {error && (
        <p className="search-error" role="alert">
          {error}
        </p>
      )}
      {message && <p role="status">{message}</p>}
      {result && current && (
          <details className="journey-scope">
            <summary>Reviewed scope and evidence details{missingCameras ? ` · gaps on ${missingCameras} ${missingCameras === 1 ? "camera" : "cameras"}` : ""}</summary>
            <p>
              {stamp(result.scope.starts_at)} to {stamp(result.scope.ends_at)} ·{" "}
              {result.topology_revision ? `Map revision ${result.topology_revision}` : "Map off"}
            </p>
            {coverage(result.coverage)}
            <p>
              Compared {result.compatible_track_count} eligible tracks. Ranked{" "}
              {result.reranked_count} by {result.topology_revision ? "appearance and camera relationships." : "appearance."}
              Review each candidate against the footage.
            </p>
          </details>
      )}
      {current && result && (
        <div ref={reviewStep} className="journey-start">
          <h3>Possible sightings</h3>
          {result.compatible_track_count > candidates.length && <p>
            This review contains {candidates.length} of {result.compatible_track_count} eligible tracks.
            Narrow the time or cameras in a new review to see other sightings.
          </p>}
          <form className="journey-controls" key={current.id + ":" + minimum} onSubmit={event => {
            event.preventDefault();
            const input = event.currentTarget.elements.namedItem("minimum") as HTMLInputElement;
            filterBy(input.value === "" ? null : input.valueAsNumber);
          }}>
            <label>Minimum appearance similarity{" "}
              <input type="number" name="minimum" min="-1" max="1" step="any"
                placeholder="No cutoff" defaultValue={minimum ?? ""} />
            </label>
            <button type="submit" className="watch">Apply cutoff</button>
            {minimum !== null && <button type="button" className="watch" onClick={() => filterBy(null)}>Clear cutoff</button>}
          </form>
          <p>Choose −1 to 1. Higher values show closer visual matches. {result.topology_revision ? "The camera map can change their order." : "Best match first."}</p>
          <p role="status"><strong>{!batch.qualifying && batch.weaker ? "No strong matches found" :
            !batch.total ? "No sightings left to review" :
            `Showing ${batch.visible.length} of ${batch.total} possible sightings`}</strong>
            {minimum !== null && ` · ${batch.qualifying} at or above ${minimum} · ${batch.weaker} below`}
          </p>
          {!!batch.weaker && <button type="button" className="watch" aria-pressed={includeWeaker}
            onClick={() => { setIncludeWeaker(!includeWeaker); setShown(batchSize); }}>
            {includeWeaker ? "Hide weaker matches" : "Review weaker matches"}
          </button>}
          {!!batch.visible.length && <>
            <p>Select matching photos to add them to the route. Select again to remove.</p>
            {!!pending.length && <button type="button" className="watch journey-primary" onClick={() => inspect(pending[0].track_id)}>Review next sighting</button>}
            <div className="compare-grid">
            <aside className="compare-pair" aria-label="Compare sightings">
              <div><strong>Locked person</strong>
                <EvidenceCrop url={`${root}/journeys/${current.id}/evidence/${anchor.media_id}`} camera={anchor.camera} /></div>
              <div><strong>#{preview.gridNumber} · {preview.camera}</strong>
                <EvidenceCrop url={`${root}/journeys/${current.id}/evidence/${preview.media_id}`} camera={preview.camera} /></div>
              <strong role="status">{visits.length - 1} selected {dirty ? " · Unsaved" : ""}</strong>
            </aside>
            <div className="sighting-grid">
              {batch.visible.map((item, index) => (
                <div key={item.track_id} onPointerEnter={e => { if (e.pointerType === "mouse") setCompare(item.track_id); }}
                  onFocus={() => setCompare(item.track_id)}>
                <button type="button" disabled={busy} aria-label={`Match #${item.gridNumber} ${item.camera}`}
                  onClick={() => decide(item.track_id, verdicts[item.track_id] ? undefined : "accepted")}
                  aria-pressed={verdicts[item.track_id] === "accepted"}>
                  <strong>#{item.gridNumber} · {item.camera} {verdicts[item.track_id] && "✓ Selected"}</strong>
                  <EvidenceCrop url={`${root}/journeys/${current.id}/evidence/${item.media_id}`} camera={item.camera} />
                  <span>{stamp(item.observed_at)}</span>
                  <b>{index >= batch.qualifying ? "Weaker · " : ""}Similarity {item.similarity.toFixed(4)}</b>
                </button>
                <div className="tile-tools">
                  <button type="button" onClick={() => setCompare(item.track_id)}>Preview</button>
                  <button type="button" onClick={e => { returnButton.current = e.currentTarget; inspect(item.track_id); }}>Footage</button>
                </div>
                </div>
              ))}
            </div>
            </div>
            {batch.visible.length < batch.total && <button type="button" className="watch"
              onClick={() => setShown(shown + batchSize)}>Show more sightings ({batch.total - batch.visible.length} remaining)</button>}
          </>}
        </div>
      )}
      <div className="journey-toolbar">
        <div className="journey-controls" role="group" aria-label="Show sightings">
          <button className="watch" aria-pressed={layer === "reviewed"} onClick={() => setLayer("reviewed")}>Reviewed route ({visits.length})</button>
          <button className="watch" aria-pressed={layer === "possible"} onClick={() => setLayer("possible")}>Possible sightings ({possible.length})</button>
          {rejected.length > 0 && <button className="watch" aria-pressed={layer === "rejected"} onClick={() => setLayer("rejected")}>Rejected ({rejected.length})</button>}
        </div>
        {current && <div className="journey-controls">
          <button className="watch" disabled={busy || !edits.length} onClick={undoDecision}>Undo decision</button>
          <button className="watch journey-save" disabled={busy || (!dirty && Boolean(current.reviewed_at))} onClick={() => save()}>Save reviewed journey</button>
        </div>}
      </div>
      {result && missingLayout && result.topology_revision > 0 &&
        <p>Some cameras have no saved map position. Their markers use schematic positions.</p>}
      {current && <p className="journey-review-status" role="status">
        {dirty ? "Unsaved review decisions" : current.reviewed_at
          ? `Saved review · expires ${stamp(current.expires_at)}`
          : "This journey review has not been saved."}
      </p>}
      <div className="journey-mobile-nav journey-controls" role="group" aria-label="Journey view">
        {(["map", "timeline", "footage"] as const).map((view) => (
          <button key={view} className="watch" aria-pressed={mobileView === view}
            onClick={() => setMobileView(view)}>{view === "map" ? "Map" : view === "timeline" ? "Timeline" : "Footage"}</button>
        ))}
      </div>
      <div className="journey-workspace" data-mobile-view={mobileView}>
        <div className="journey-view-map">
          <div className="journey-controls">
            <button className="watch" aria-pressed={!networkView} onClick={() => setNetworkView(false)}>Journey</button>
            <button className="watch" aria-pressed={networkView} onClick={() => setNetworkView(true)}>On camera map</button>
            {dirty ? "Draft route" : current?.reviewed_at ? "Saved route" : "Preview"}
          </div>
          {networkView ? <CameraRoute network={result?.display_map} visits={visits} coverage={gaps}
            zone={timeZone} selected={selected.track_id} inspect={inspect} searchRevision={result?.topology_revision} /> :
          <ArchiveJourneyMap reviewed={visits} extra={layer === "possible" ? possible : layer === "rejected" ? rejected : []}
            extraKind={layer === "rejected" ? "rejected" : "possible"}
            layout={result?.layout ?? {}} coverage={gaps} selected={selected.track_id}
            reference={anchor.track_id} stamp={stamp} select={(id) => selectVisit(id, true)} />}
        </div>
        <section className="journey-timeline journey-view-timeline" aria-label="Journey timeline">
          <h4>{layer === "possible" ? "Possible sightings" : layer === "rejected" ? "Rejected sightings" : "Reviewed timeline"}</h4>
          {rows.length === 0
            ? <p>{result ? "No sightings in this layer." : "Review indexed coverage to look for further sightings."}</p>
            : <ol ref={timeline}>
              {rows.map((visit, index) => (
                <li key={visit.track_id}>
                  <button className="watch journey-timeline-entry"
                    ref={visit.track_id === selected.track_id ? selectedRow : undefined}
                    data-visit={visit.track_id}
                    aria-pressed={visit.track_id === selected.track_id} onClick={() => selectVisit(visit.track_id, true)}>
                    <span className="journey-visit-number" aria-hidden="true">{layer === "reviewed" ? index + 1 : layer === "rejected" ? "×" : "?"}</span>
                    <span>{layer === "reviewed" && <span className="journey-visually-hidden">Visit {index + 1} · </span>}
                      <strong>{visit.gridNumber && `#${visit.gridNumber} · `}{visit.camera}</strong> · {visit.location ?? "Location unassigned"}<br />
                      {stamp(visit.observed_at)} · {visit.track_id === anchor.track_id ? "Reference" :
                        layer === "reviewed" ? "Accepted sighting" : layer === "rejected" ? "Rejected" : "Unreviewed"}
                    </span>
                  </button>
                  {layer === "reviewed" && index > 0 && hasRouteGap(rows[index - 1], visit, gaps) &&
                    <small className="journey-gap-note">Archive gap since the previous sighting</small>}
                </li>
              ))}
            </ol>}
        </section>
        <section className="journey-view-footage" ref={footage} tabIndex={-1} aria-label="Selected footage" data-visit={selected.track_id}>
          <div className="journey-panel-heading">
            <h4>{number ? `Visit ${number}${selected.track_id === anchor.track_id ? " · reference" : ""}`
              : layer === "rejected" ? "Rejected sighting" : "Possible sighting"}</h4>
            <div className="journey-controls">
              <button className="watch" disabled={position <= 0} onClick={() => selectVisit(availableRows[position - 1].track_id)}>Previous</button>
              <button className="watch" disabled={position >= availableRows.length - 1} onClick={() => selectVisit(availableRows[position + 1].track_id)}>Next</button>
            </div>
          </div>
          {current && <button className="watch" onClick={() => {
            const target = returnButton.current?.isConnected ? returnButton.current : reviewStep.current;
            target?.focus({preventScroll: true}); target?.scrollIntoView({block:"center"});
          }}>Back to sightings</button>}
          <div className="journey-evidence">{evidence(selected)}</div>
          <ArchiveJourneyClip key={selected.track_id} site={site} visit={selected} active={active && workspaceActive} mobileView={mobileView} />
          {selectedCandidate && <>
            <div className="journey-controls">
              <button className="watch" disabled={busy} aria-pressed={verdicts[selected.track_id] === "accepted"}
                onClick={() => decide(selected.track_id, "accepted")}>Accept sighting</button>
              <button className="watch" disabled={busy} aria-pressed={verdicts[selected.track_id] === "rejected"}
                onClick={() => decide(selected.track_id, "rejected")}>Reject sighting</button>
              {verdicts[selected.track_id] && <button className="watch" disabled={busy} onClick={() => decide(selected.track_id)}>Clear decision</button>}
            </div>
            <details className="journey-candidate-details">
              <summary>Comparison details</summary>
              <p>Appearance similarity {selectedCandidate.similarity.toFixed(3)} · {reasons[selectedCandidate.topology_reason] ??
                selectedCandidate.topology_reason.replaceAll("_", " ")}</p>
            </details>
          </>}
        </section>
      </div>
      {showReport && result && current && (
            <JourneyReport
              id={current.id}
              zone={timeZone}
              scope={result.scope}
              site={site}
              visits={savedVisits}
              pendingCount={candidates.length - savedVisits.length + 1 - savedRejected}
              rejectedCount={savedRejected}
              referenceId={anchor.track_id}
              layout={result.layout}
              network={result.display_map}
              coverage={result.coverage.map((row) => ({
                ...row,
                camera: cameraLabel(row.camera_id),
              }))}
              topologyRevision={result.topology_revision}
              model={result.appearance_model}
              reviewedAt={current.reviewed_at}
              close={() => setShowReport(false)}
            />
      )}
    </section>
  );
}
