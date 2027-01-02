import { durationLabel, searchWindow, type ExactWindow } from "./search-window";
import { formatLocalInputDisplay, formatSearchablePercent, formatSiteDateTime, formatSiteDateTimeWithMs } from "./ui-format";
import type { FrameDraft } from "./paused-frame";
import { reviewStatus } from "./review-status";
import { useId, useRef } from "react";
import { readJsonStorage, removeStorage, writeStorage } from "./browser-storage";
import { useUnsavedWork, useWorkspaceActive } from "./workspace-active";
import { usePhotoPicker, inputLabel } from "./photo-picker";
import { SearchPhoto } from "./search-photo";
import { Watch } from "./archive";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { ArrowLeft, LockKeyhole, Search, SlidersHorizontal } from "lucide-react";
import {
  JourneyReview,
  SavedJourneys,
  type JourneyEvidence,
} from "./journey-review";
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
type Area = { mode: "all" | "exact" | "nearby"; ids: string[] };
type Interpretation = {
  sort?: string;
  limit?: number;
  fewest?: boolean;
  input_mode?: string;
  conflicts?: string[];
  prompt_window?: { starts_at: string; ends_at: string } | null;
  suggested_window?: { starts_at: string; ends_at: string };
  area?: Area;
  status: string;
  intent?: string;
  subject?: string | null;
  appearance_phrase?: string;
  omitted?: string[];
  reduction_approved?: boolean;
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
    indexed_only?: boolean;
    can_submit?: boolean;
    coverage?: {
      camera_id: string;
      covered_seconds: number;
      missing_seconds: number;
      registered_seconds?: number;
      searchable_intervals?: { starts_at: string; ends_at: string }[];
      index_gaps?: { starts_at: string; ends_at: string; reason: string }[];
    }[];
    work_counts?: Record<string, number>;
    estimate?: { new_work_seconds: number; baseline_stages: string[] };
  };
  coverage?: NonNullable<Result["processing"]>["coverage"];
  unavailable_recordings?: unknown[];
  execution_available?: boolean;
  message?: string;
  statistic?: Statistic;
  conversation?: ConversationTurn[];
  context_plan_id?: string;
  decision?: { draft_id: string; token: string; omitted: string[]; expires_at: string };
};
type Match = {
  revision_id: string;
  recording_start: string;
  recording_end: string;
  track_id: string;
  track_key: string;
  media_id: string;
  camera: string;
  camera_id?: string;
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
  upper_color?: string;
  garment_check?: string;
  input_mode?: string;
  saved_review?: boolean;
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
class SearchStarting extends Error {}

const api = async <T,>(
  path: string,
  method = "GET",
  body?: object,
  headers: Record<string, string> = {},
  signal?: AbortSignal,
): Promise<T> => {
  const response = await fetch(path, {
    method,
    signal,
    headers: { "Content-Type": "application/json", ...headers },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (response.status === 503 && response.headers.get("X-Search-State") === "warming")
    throw new SearchStarting("Search is still starting. Retry this review shortly.");
  if (!response.ok)
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : `Request failed (${response.status})`,
    );
  return data as T;
};
const stamp = (value: string, timeZone: string) =>
  formatSiteDateTime(value, timeZone);

function reviewRange(start: string, end: string, zone: string) {
  const first = new Date(start);
  const last = new Date(end);
  const date = new Intl.DateTimeFormat("en-GB", {
    timeZone: zone, year: "numeric", month: "short", day: "numeric",
  });
  const clock = new Intl.DateTimeFormat("en-GB", {
    timeZone: zone, hourCycle: "h23", hour: "2-digit", minute: "2-digit",
    second: first.getUTCSeconds() || last.getUTCSeconds() ? "2-digit" : undefined,
    timeZoneName: "shortOffset",
  });
  if (date.format(first) !== date.format(last) || first.getUTCMilliseconds() || last.getUTCMilliseconds())
    return formatSiteDateTimeWithMs(start, zone) + " to " + formatSiteDateTimeWithMs(end, zone);
  const offset = (value: Date) => clock.formatToParts(value).find(p => p.type === "timeZoneName")?.value;
  if (offset(first) !== offset(last)) return stamp(start, zone) + " to " + stamp(end, zone);
  return date.format(first) + " · " + clock.format(first).replace(offset(first) ?? "", "").trim() +
    " – " + clock.format(last);
}
function localInput(value: string | undefined, timeZone: string) {
  return value && Number.isFinite(Date.parse(value))
    ? new Date(value)
        .toLocaleString("sv-SE", { timeZone, hour12: false })
        .replace(" ", "T")
    : "";
}

type SearchDate = {
  within_limit: boolean; day: string; first: string; last: string; earliest: string;
  suggestions?: (ExactWindow & { camera: string })[];
};

function SearchSummary({ plan, zone, cameraNames, children }: {
  plan: Result; zone: string; cameraNames: Map<string, string>; children: React.ReactNode;
}) {
  const scope = plan.interpretation;
  const range = scope.time_range;
  if (!range || !plan.processing?.indexed_only) return null;
  const rows = plan.processing.coverage ?? [];
  const ids = scope.camera_scope?.included_camera_ids ?? rows.map(row => row.camera_id);
  const coverage = new Map(rows.map(row => [row.camera_id, row]));
  const duration = Date.parse(range.ends_at) - Date.parse(range.starts_at);
  const ready = ids.reduce((sum, id) => sum + (coverage.get(id)?.covered_seconds ?? 0), 0);
  const group = (id: string) => {
    const row = coverage.get(id);
    if (!row?.covered_seconds) return "Unavailable";
    return row.missing_seconds > 0 ? "Partial" : "Full interval";
  };
  return <section className="review-overview" aria-label="Reviewed search scope">
    <strong>{reviewRange(range.starts_at, range.ends_at, zone)}</strong>
    <p>{durationLabel(duration)} &middot; {formatSearchablePercent(ready, duration / 1000 * ids.length, true)}</p>
    {scope.topology_aware && <p>Using map v{scope.topology_revision}</p>}
    {!!scope.location?.length && <p>{scope.location.map(item => (item.excluded ? "Exclude " : "") + item.name).join(", ")}</p>}
    {!!scope.camera_scope?.excluded_camera_ids.length && <details>
      <summary>Outside your selection ({scope.camera_scope.excluded_camera_ids.length})</summary>
      {scope.camera_scope.excluded_camera_ids.map(id => cameraNames.get(id) ?? id).join(", ")}
    </details>}
    {children}
    {["Full interval", "Partial", "Unavailable"].map(label => {
      const cameras = ids.filter(id => group(id) === label).sort((a, b) =>
        (cameraNames.get(a) ?? a).localeCompare(cameraNames.get(b) ?? b, "en", { numeric: true }));
      if (!cameras.length) return null;
      return <div className="review-group" key={label}>
        <h3>{label} ({cameras.length})</h3>
        {label === "Partial" && <small>Only these times will be searched.</small>}
        {label === "Unavailable" && <small>These cameras will be skipped.</small>}
        {cameras.map(id => {
          const row = coverage.get(id);
          return <div key={id}>
            <b>{cameraNames.get(id) ?? id}</b>
            {!row && " - Coverage unconfirmed"}
            {label === "Partial" && row?.searchable_intervals?.map(span =>
              <div key={span.starts_at}>{reviewRange(span.starts_at, span.ends_at, zone)}</div>)}
            {!!row?.index_gaps?.length && <details>
              <summary>View gaps</summary>
              {row.index_gaps.map((gap, i) => <div key={i}>
                {stamp(gap.starts_at, zone)} to {stamp(gap.ends_at, zone)} &middot; {gap.reason.replaceAll("_", " ")}
              </div>)}
            </details>}
          </div>;
        })}
      </div>;
    })}
  </section>;
}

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
        {plan.segment_count} {plan.segment_count === 1 ? "segment" : "segments"} · {counts.cached} cached jobs ·{" "}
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
  assigned,
  initial,
  resume,
  capture,
  interval,
  savedJourney = "",
  origin,
  reloaded = false,
  setRequestUrl,
}: {
  assigned?: {site:Site; cameras:Camera[]; locations:Location[]};
  initial: string;
  capture?: FrameDraft;
  resume: string;
  savedJourney?: string;
  interval?: { camera: string; start: string; end: string; zone: string };
  origin?: { label: string; returnTo: () => void };
  reloaded?: boolean;
  setRequestUrl: (request: string) => void;
}) {
  const [sites, setSites] = useState<Site[]>([]);
  const siteId = initial;
  const photo = useMemo(() => new SearchPhoto(siteId), [siteId]);
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [locations, setLocations] = useState<Location[]>([]);
  const [capabilities, setCapabilities] = useState<Capability[]>([]);
  const [day, setDay] = useState("");
  const [prompt, setPrompt] = useState("");
  const [followUp, setFollowUp] = useState("");
  const [result, setResult] = useState<Result>();
  const [selected, setSelected] = useState<string[]>([]);
  const [from, setFrom] = useState(() => interval ? localInput(interval.start, interval.zone) : "");
  const [until, setUntil] = useState(() => interval ? localInput(interval.end, interval.zone) : "");
  const [coverageCamera, setCoverageCamera] = useState(interval?.camera || "");
  const [exactWindow, setExactWindow] = useState<ExactWindow | undefined>(
    interval?.start && interval.end ? interval : undefined,
  );
  const [cameraFilter, setCameraFilter] = useState<string[]>([]);
  const [area, setArea] = useState<Area>();
  const [panel, openPanel] = useState("");
  const [meridiem, setMeridiem] = useState<"am" | "pm">();
  const [overrides, resolve] = useState<string[]>([]);
  const [dirty, markDirty] = useState(false);
  const [expired, expire] = useState(false);
  const [mapChanged, setMapChanged] = useState(false);
  const [saved, saveScope] = useState<Interpretation>();
  const [pending, setPending] = useState("");
  const [context, setContext] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const workspaceActive = useWorkspaceActive();
  const fieldId = useId();
  const [requestId, setRequestId] = useState(resume);
  const [indexedOnly, setIndexedOnly] = useState(false);
  const [lock, setLock] = useState<{
    key: string;
    reference: JourneyEvidence;
    journeyId?: string;
  }>();
  const [journeysReload, setJourneysReload] = useState(0);
  const [journeyOpen, setJourneyOpen] = useState(false);
  const [reviewDirty, setReviewDirty] = useState(false);
  useUnsavedWork(
    "journey-review:" + fieldId,
    reviewDirty ? "Journey review decisions" : null,
  );
  useEffect(() => {
    if (!reviewDirty) return;
    const beforeUnload = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", beforeUnload);
    return () => window.removeEventListener("beforeunload", beforeUnload);
  }, [reviewDirty]);
  const [journeyInstance, setJourneyInstance] = useState(0);
  const lockKey = `personreid-locked:${siteId}:${requestId}`;
  const activeLock = lock?.key === lockKey ? lock : undefined;
  const locked = activeLock?.reference;
  const directJourney = useRef("");
  useEffect(() => {
    if (!savedJourney || !resume || !workspaceActive || directJourney.current === savedJourney) return;
    let active = true;
    api<{ id: string; reference: JourneyEvidence }[]>(
      `/v2/sites/${siteId}/search-requests/${resume}/journeys`,
    ).then(rows => {
      if (!active) return;
      directJourney.current = savedJourney;
      const item = rows.find(row => row.id === savedJourney);
      if (!item) {
        setError("The saved journey is no longer available. Review other results below.");
        return;
      }
      setIndexedOnly(true);
      lockSighting(item.reference, item.id);
    }).catch(reason => { if (active) setError(String(reason)); });
    return () => { active = false; };
  }, [savedJourney, resume, siteId, workspaceActive]);
  useEffect(() => {
    if (!siteId || !requestId) return;
    setJourneyOpen(false);
    setReviewDirty(false);
    const { value: data, corrupt } = readJsonStorage<{ reference?: JourneyEvidence; journeyId?: string }>(
      "session",
      lockKey,
    );
    if (corrupt) removeStorage("session", lockKey);
    if (data) {
      setLock({
        key: lockKey,
        reference: (data.reference ?? data) as JourneyEvidence,
        journeyId: data.journeyId,
      });
      setJourneyOpen(true);
    }
  }, [lockKey, siteId, requestId]);

  function lockSighting(match?: JourneyEvidence, journeyId?: string, focus = true) {
    if (focus && match && activeLock && reviewDirty &&
        !window.confirm("Open a different review and discard unsaved decisions?")) return;
    setLock(match ? { key: lockKey, reference: match, journeyId } : undefined);
    if (focus) {
      setJourneyOpen(Boolean(match));
      setReviewDirty(false);
      setJourneyInstance((value) => value + 1);
    }
    if (match)
      writeStorage("session", lockKey, JSON.stringify({ reference: match, journeyId }));
    else removeStorage("session", lockKey);
    if (match && focus)
      requestAnimationFrame(() => {
        const panel = document.getElementById(fieldId + "-locked-person");
        panel?.focus({ preventScroll: true });
        panel?.scrollIntoView({ block: "start" });
      });
  }

  function returnToResults(changeReference = false) {
    setJourneyOpen(false);
    requestAnimationFrame(() => {
      const match = changeReference ? searchResults?.results.find((row) => row.media_id !== locked?.media_id) : locked;
      const row = match && document.getElementById(fieldId + "-hit-" + match.media_id);
      const target = row || document.getElementById(fieldId + "-resume-journey");
      target?.focus({preventScroll: true});
      target?.scrollIntoView({block: "nearest"});
    });
  }
  const [reviewTitle, title] = useState("");
  const [resultIssue, setResultIssue] = useState("");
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
  const key = useRef({plan:"",value:""});
  const liveResults = useRef<{request:string; promise:Promise<SearchResults>; controller:AbortController} | undefined>(undefined);
  const [waitingFor, setWaitingFor] = useState("");
  const [startingFor, setStartingFor] = useState("");
  const submitted = useRef({request:"",headers:{} as Record<string,string>});
  const [needsPhoto, requirePhoto] = useState(false);
  const [showOrigin, setShowOrigin] = useState(Boolean(capture));
  const attachment = usePhotoPicker(photo, busy, () => {
    forgetReviews(); setResult(undefined); setContext(""); setPending(""); setError(""); setFollowUp("");
    markDirty(true); requirePhoto(false);
  }, () => setShowOrigin(false));
  useUnsavedWork(
    "search-draft:" + fieldId,
    !requestId && (prompt.trim() || attachment.ready || dirty) ? "Search draft" : null,
  );
  useEffect(() => {
    if (!capture?.image) return;
    const file = capture.image;
    capture.image = undefined;
    void attachment.attachFrame(file);
  }, [capture]);
  useEffect(() => {
    if (!showOrigin || !capture) return;
    const clearFrame = () => {
      attachment.remove();
      requirePhoto(true);
    };
    const timer = window.setTimeout(clearFrame, 15 * 60 * 1000);
    window.addEventListener("pagehide", clearFrame);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("pagehide", clearFrame);
    };
  }, [capture, showOrigin]);
  const selectionStart = useRef(0);
  useEffect(() => {
    if (!attachment.hasSource) { selectionStart.current=0; return; }
    if (!selectionStart.current) selectionStart.current = Date.now();
    const delay = Math.min(900000,selectionStart.current+3600000-Date.now());
    const timer = setTimeout(()=>{
      attachment.remove();
      requirePhoto(true);
    },Math.max(0,delay));
    return () => clearTimeout(timer);
  },[attachment.hasSource, result, requestId]);
  const site = sites.find((item) => item.id === siteId);
  const plannedIds =
    result?.interpretation.camera_scope?.included_camera_ids ?? [];
  const scopeChanged =
    selected.length !== plannedIds.length ||
    selected.some((id) => !plannedIds.includes(id));
  const zone = site?.timezone || "UTC";
  const timing = useMemo(() => searchWindow(from, until, zone, exactWindow), [from, until, zone, exactWindow]);
  const endInput = useRef<HTMLInputElement>(null);
  const reviewHeading = useRef<HTMLHeadingElement>(null);
  const scopeEditor = useRef<HTMLDetailsElement>(null);
  function editTime() {
    openPanel("time");
    requestAnimationFrame(() => {
      endInput.current?.focus();
      endInput.current?.scrollIntoView({ block: "center" });
    });
  }
  const [layout, setLayout] = useState<"grid" | "list">("grid");
  const [dates, setDates] = useState<SearchDate[]>();
  const [datesFailed, setDatesFailed] = useState(false);
  const imageOnly = attachment.ready && (result?.interpretation.input_mode === "image" || !prompt.trim());
  const showTimes = panel === "time" || Boolean(result?.processing?.indexed_only && !result.processing.can_submit);
  useEffect(() => {
    if (!siteId || !showTimes || !workspaceActive) return;
    let active = true;
    setDates(undefined);
    setDatesFailed(false);
    api<{dates: SearchDate[]}>(`/v2/sites/${siteId}/indexing-schedules/search-times?image_only=${imageOnly}`)
      .then(data => { if (active) setDates(data.dates); })
      .catch(() => { if (active) setDatesFailed(true); });
    return () => { active = false; };
  }, [siteId, showTimes, imageOnly, workspaceActive]);

  function selectWindow(start: string, end: string) {
    setDay("");
    setFrom(localInput(start, zone));
    setUntil(localInput(end, zone));
    changed("time");
  }
  const latest = dates?.[0];
  const suggestion = dates?.flatMap(date => date.suggestions ?? []).find(item =>
    cameras.some(c => c.id === item.camera) &&
    (!coverageCamera || coverageCamera === item.camera) &&
    (!cameraFilter.length || cameraFilter.includes(item.camera)));
  const fits = latest && latest.within_limit && Date.parse(latest.last) - Date.parse(latest.earliest) <= 31 * 86400000;
  const available = <div className="indexed-times">
    <strong>{assigned ? "Searchable times on assigned cameras" : "Searchable times across the site"}</strong>
    {datesFailed ? <a href={assigned ? "#assigned-coverage" : `/coverage?site=${siteId}`}>Check available times in Coverage</a>
      : !dates ? <span>Checking dates...</span>
      : !latest ? <a href={assigned ? "#assigned-coverage" : `/registry?site=${siteId}#indexing`}>No indexed times yet. Check indexing</a>
      : <>
        {suggestion && <button type="button" disabled={busy} onClick={() => {
          selectWindow(suggestion.start, suggestion.end);
          setExactWindow({ start: suggestion.start, end: suggestion.end });
          setCoverageCamera(suggestion.camera);
          openPanel("time");
        }}>
          Use {cameras.find(c => c.id === suggestion.camera)?.name} only &middot; {reviewRange(suggestion.start, suggestion.end, zone)} ({durationLabel(Date.parse(suggestion.end) - Date.parse(suggestion.start))})
        </button>}
        {fits && <button type="button" disabled={busy} onClick={() => selectWindow(latest.earliest, latest.last)}>All searchable footage</button>}
        <label>Recent dates
          <select value="" disabled={busy} onChange={e => {
            const choice = dates.find(row => row.day === e.target.value);
            if (choice) selectWindow(choice.first, choice.last);
          }}>
            <option value="">Choose a recording date</option>
            {dates.map(row => <option key={row.day} value={row.day}>{formatSiteDateTime(row.first, zone, { zoneName: false })} to {formatSiteDateTime(row.last, zone)}</option>)}
          </select>
        </label>
        <small>Or enter a full day or a start and end below.</small>
      </>}
  </div>;
  const deadline = result?.processing?.expires_at ?? result?.decision?.expires_at;
  useEffect(() => {
    expire(false);
    if (!deadline) return;
    const timer = setTimeout(
      () => expire(true),
      Math.max(0, Date.parse(deadline) - Date.now()),
    );
    return () => clearTimeout(timer);
  }, [deadline]);
  const planning = useRef(false);
  const generation = useRef(0);
  useEffect(() => () => { generation.current++; }, [siteId]);
  const previous = useRef<Array<() => void>>([]);
  const [backCount, setBackCount] = useState(0);
  function saveReview() {
    if (!result || result.decision) return;
    previous.current = [...previous.current.slice(-9), () => {
      accept(result);
      setPrompt(prompt); setFrom(from); setUntil(until); setDay(day);
      setArea(area); setCameraFilter(cameraFilter); setCoverageCamera(coverageCamera);
      setExactWindow(exactWindow); setMeridiem(meridiem); resolve(overrides);
      setSelected(selected); setContext(context); setPending(pending); setFollowUp("");
      setRequestId(requestId); setRequestUrl(requestId); setSearchResults(searchResults);
      setError(""); setJourneyOpen(false);
    }];
    setBackCount(previous.current.length);
  }
  function forgetReviews() {
    generation.current++;
    previous.current = [];
    setBackCount(0);
  }
  function changed(field: string) {
    markDirty(true);
    if (field === "time") setExactWindow(undefined);
    // A single timestamp has no runnable bounds. Keep the explicit choice
    // of a window while the operator adjusts its endpoints before review.
    if (field === "time" && result?.interpretation.suggested_window) return;
    resolve((old) => old.filter((key) => key !== field));
  }
  function filters() {
    return {
      camera_ids: cameraFilter.length ? cameraFilter : undefined,
      coverage_camera_id: coverageCamera || undefined,
      coverage_window: exactWindow && { start: exactWindow.start, end: exactWindow.end },
      window: !exactWindow && (from || until)
        ? { start: from, end: until, timezone: zone } : null,
      area,
      meridiem,
      overrides,
    };
  }
  function accept(value: Result) {
    setResult(value);
    requestAnimationFrame(() => {
      reviewHeading.current?.focus({ preventScroll: true });
      reviewHeading.current?.scrollIntoView({ block: "start" });
    });
    setMapChanged(false);
    markDirty(false);
    openPanel("");
    setSelected(value.interpretation.camera_scope?.included_camera_ids ?? []);
  }
  function restore(scope?: Interpretation) {
    setDay("");
    setFrom(localInput(scope?.time_range?.starts_at, zone));
    setUntil(localInput(scope?.time_range?.ends_at, zone));
    setArea(scope?.area ?? undefined);
    setCameraFilter([]);
    setCoverageCamera("");
    setExactWindow(undefined);
    setMeridiem(undefined);
    resolve([]);
    markDirty(true);
  }
  function picker(field: "time" | "location") {
    return (
      <button
        type="button"
        className="filter-action"
        disabled={busy || !site}
        aria-expanded={panel === field}
        onClick={() => openPanel(panel === field ? "" : field)}
      >
        {field === "time" ? "Set date and time" : "Set location"}
      </button>
    );
  }
  function chooseField(field: "time" | "location") {
    return (
      <button
        type="button"
        className="filter-action"
        disabled={busy || !site}
        aria-expanded={panel === field}
        onClick={() => openPanel(panel === field ? "" : field)}
      >
        {field === "time" ? "Choose date and time" : "Choose location"}
      </button>
    );
  }
  const reviewText = pending && pending !== "Review scope" ? pending : prompt;
  const suggested = result?.interpretation.suggested_window;
  const reviewBlocker = !site ? "Waiting for the site to load."
    : busy ? "Please wait for the current request to finish."
    : attachment.blocked ? attachment.blocker
    : area && area.mode !== "all" && !area.ids.length ? "Choose a location or clear the location filter."
    : "";
  const clockDate = from.slice(0, 10) || reviewText.match(/\d{4}-\d{2}-\d{2}/)?.[0];
  const editor = (
    <fieldset className="filter-editor" disabled={busy}>
      {panel === "time" ? (
        <>
          <legend>When to search ({zone})</legend>
          {available}
          <label>Full day
            <input type="date" value={day} onChange={event=>{
              const date = event.target.value;
              setDay(date);
              setFrom(date ? date+"T00:00" : "");
              const midnight = Date.parse(date+"T00:00:00Z");
              setUntil(date ? new Date(midnight + 86400000).toISOString().slice(0,10)+"T00:00" : "");
              changed("time");
            }}/>
          </label>
          <label>
            Start
            <input
              type="datetime-local"
              step="1"
              value={from}
              onChange={(e) => {
                setDay(""); setFrom(e.target.value);
                changed("time");
              }}
            />
          </label>
          <label>
            End
            <input
              type="datetime-local"
              step="1"
              ref={endInput}
              aria-invalid={!!timing.error}
              aria-describedby={fieldId + "-time-feedback"}
              value={until}
              onChange={(e) => {
                setDay(""); setUntil(e.target.value);
                changed("time");
              }}
            />
          </label>
          <small id={fieldId + "-time-feedback"} aria-live="polite">
            {timing.duration && <strong>Duration {timing.duration} </strong>}
            {timing.error ? <span className="time-error">{timing.error}</span> :
              "For overnight footage, choose the next date for End. Search up to 31 days at once."}
          </small>
        </>
      ) : (
        <>
          <legend>Camera area</legend>
          <select
            aria-label="Area coverage"
            value={area?.mode ?? ""}
            onChange={(e) => {
              const mode = e.target.value as Area["mode"];
              if (mode === "all") setCameraFilter([]);
              setArea(
                mode
                  ? { mode, ids: mode === "all" ? [] : (area?.ids ?? []) }
                  : undefined,
              );
              changed("location");
            }}
          >
            <option value="">Use prompt</option>
            <option value="all">All cameras</option>
            <option value="exact">Selected areas and subareas</option>
            <option value="nearby">Include linked cameras nearby</option>
          </select>
          {area?.mode !== "all" &&
            locations.map((place) => (
              <label key={place.id}>
                <input
                  type="checkbox"
                  checked={!!area?.ids.includes(place.id)}
                  onChange={(e) => {
                    const ids = area?.ids ?? [];
                    setArea({
                      mode: area?.mode ?? "exact",
                      ids: e.target.checked
                        ? [...ids, place.id]
                        : ids.filter((id) => id !== place.id),
                    });
                    changed("location");
                  }}
                />
                {place.name}
              </label>
            ))}
          <details>
            <summary>Choose cameras {cameraFilter.length ? `(${cameraFilter.length} selected)` : ""}</summary>
            <small>Only matching cameras within your search area will be used.</small>
            <div className="camera-checks">
              {cameras.map(camera => (
                <label key={camera.id}>
                  <input type="checkbox" checked={cameraFilter.includes(camera.id)}
                    onChange={event => {
                      const checked = event.currentTarget.checked;
                      setCameraFilter(current => checked
                        ? [...current, camera.id]
                        : current.filter(id => id !== camera.id));
                      if (area?.mode === "all") setArea(undefined);
                      changed("location");
                    }} />
                  {camera.name}
                </label>
              ))}
            </div>
          </details>
          {!locations.length && (
            <small>Assign locations in Setup to narrow the camera list.</small>
          )}
        </>
      )}
      <button type="button" onClick={() => openPanel("")}>
        Done
      </button>
    </fieldset>
  );
  const cameraNames = useMemo(
    () => new Map(cameras.map((item) => [item.id, item.name])),
    [cameras],
  );
  const cameraLocations = useMemo(() => {
    const names = new Map(locations.map((place) => [place.id, place.name]));
    return new Map(cameras.flatMap((camera) => {
      const location = camera.location_id && names.get(camera.location_id);
      return location ? [[camera.id, location] as const] : [];
    }));
  }, [cameras, locations]);

  useEffect(() => {
    let live = true;
    if (assigned) { setSites([assigned.site]); return; }
    api<Site[]>("/v2/sites")
      .then((items) => {
        if (live) setSites(items);
      })
      .catch((reason) => { if (live) setError(String(reason)); });
    return () => { live = false; };
  }, []);
  useEffect(() => {
    if (!siteId || !workspaceActive) return;
    let live = true;
    if (assigned) {
      setCameras(assigned.cameras);
      setLocations(assigned.locations);
      api<{capabilities:Capability[]}>("/v2/sites/"+siteId+"/search-plans/capabilities")
        .then(value => {if (live) setCapabilities(value.capabilities);})
        .catch(reason => {if (live) setError(String(reason));});
      return () => {live=false;};
    }
    Promise.all([
      api<{ cameras: Camera[]; locations: Location[] }>(`/v2/sites/${siteId}`),
      api<{ edges: unknown[]; revision: number }>(
        `/v2/sites/${siteId}/topology`,
      ),
      api<{ revision: number | null; version: number; available: boolean }>(
        `/v2/sites/${siteId}/topology/search`,
      ),
      api<{ capabilities: Capability[] }>(
        `/v2/sites/${siteId}/search-plans/capabilities`,
      ),
    ])
      .then(([registry, , mapPref, capabilityResponse]) => {
        if (!live) return;
        setCameras(registry.cameras);
        setLocations(registry.locations);
        setCapabilities(capabilityResponse.capabilities);
        setResult((current) => {
          const prevVer = (current?.interpretation as (Interpretation & { map_search_version?: number }) | undefined)?.map_search_version;
          if (prevVer !== undefined && (mapPref.version !== prevVer || !mapPref.available)) {
            setMapChanged(true);
          }
          return current;
        });
      })
      .catch((reason) => { if (live) setError(String(reason)); });
    return () => { live = false; };
  }, [siteId, workspaceActive]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!siteId || busy || planning.current || attachment.blocked) return;
    if (!attachment.ready && (needsPhoto || !prompt.trim())) {
      setError(needsPhoto ? "Attach the photo again or choose text only." : "Add a photo or describe the person.");
      return;
    }
    if (timing.error) return editTime();
    if (context && pending && pending !== "Review scope") return refine(event, pending, context);
    if (!canReplaceReview()) return;
    planning.current = true;
    const version = ++generation.current;
    setBusy(true);
    setError("");
    setResult(undefined);
    setRequestId("");
    setRequestUrl("");
    setSearchResults(undefined);
    try {
      const value = await api<Result>(
        `/v2/sites/${siteId}/search-plans`,
        "POST",
        { prompt, ...filters() },
        photo.headers(),
      );
      if (version !== generation.current) return;
      accept(value);
      if (value.processing?.plan_id) {
        setContext(value.processing.plan_id);
        setPending("Review scope");
      }
    } catch (reason) {
      setError(String(reason));
    } finally {
      planning.current=false;
      setBusy(false);
    }
  }
  function canReplaceReview() {
    return !reviewDirty || window.confirm("Plan another search and discard unsaved journey decisions?");
  }

  async function revise() {
    if (!siteId || !result?.processing?.plan_id || dirty) return;
    if (!canReplaceReview()) return;
    setBusy(true);
    setError("");
    setRequestId("");
    setRequestUrl("");
    setSearchResults(undefined);
    try {
      const value = await api<Result>(
        `/v2/sites/${siteId}/search-plans/${result.processing.plan_id}/scope`,
        "POST",
        {
          camera_ids: selected,
          starts_at: result.interpretation.time_range!.starts_at,
          ends_at: result.interpretation.time_range!.ends_at,
        },
        photo.headers(),
      );
      accept(value);
      setCameraFilter(selected);
      setCoverageCamera("");
      if (value.processing?.plan_id) {
        setContext(value.processing.plan_id);
        setPending("Review scope");
      }
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
    }
  }
  async function refine(event: FormEvent, message = followUp, prior = "") {
    event.preventDefault();
    if (timing.error) return editTime();
    const plan = prior || result?.processing?.plan_id || result?.context_plan_id;
    if (!siteId || busy || planning.current || !message.trim() || !canReplaceReview()) return;
    planning.current = true;
    const version = ++generation.current;
    setBusy(true);
    setError("");
    try {
      const range = result?.interpretation.time_range;
      const report = result?.statistic;
      const leader = report?.leaders.length === 1 ? report.leaders[0].camera_id : undefined;
      const anaphoricPlace = /\b(?:there|that camera|previous camera|prior camera|same camera|same place|same location|that area|same area)\b/i.test(message);
      if (report && anaphoricPlace && !leader) throw Error("Choose a camera. There is no single leading camera.");
      const value = await api<Result>(
        '/v2/sites/' + siteId + '/search-plans' + (plan ? '/' + plan + '/follow-up' : ''),
        "POST",
        {
          prompt: message,
          ...(plan ? (dirty ? filters() : {}) : report && range ? {
            coverage_window: {start: range.starts_at, end: range.ends_at},
            camera_ids: anaphoricPlace && leader ? [leader] : result?.interpretation.camera_scope?.included_camera_ids,
          } : { ...filters(), draft_prompt: prompt.trim() || undefined }),
          ...(plan ? {preserve_cameras: false} : {}),
        }, photo.headers(),
      );
      if (version !== generation.current) return;
      saveReview();
      // Only commit a mode switch after the server accepts a new review.
      if (attachment.ready && (value.processing || value.decision)) {
        if (value.interpretation.input_mode === "text") attachment.detach();
        if (value.interpretation.input_mode === "image") setPrompt("");
      }
      setRequestId(""); setRequestUrl(""); setSearchResults(undefined);
      setJourneyOpen(false); setLock(undefined);
      accept(value);
      const next = value.processing?.plan_id || value.context_plan_id || "";
      setContext(next);
      setPending(next ? (value.processing ? "Review scope" : message) : "");
      if (!plan && value.processing && value.interpretation.appearance_phrase && !result?.interpretation.appearance_phrase) setPrompt(message);
      if (!plan && !value.processing && value.status === "clarification" && value.interpretation.appearance_phrase && !value.interpretation.time_range) {
        const revised = /^(actually|instead|replace)\b/i.test(message.trim()) ? message : [prompt, message].join(" ");
        if (revised.length <= 2000) setPrompt(revised);
      }
      if (value.statistic) setPrompt(message);
      if (value.status === "unsupported") {
        setFollowUp("");
        return;
      }
      if (value.interpretation.time_range && !value.interpretation.conflicts?.includes("time")) {
        setFrom(localInput(value.interpretation.time_range.starts_at, zone));
        setUntil(localInput(value.interpretation.time_range.ends_at, zone));
        setExactWindow(undefined); setDay("");
      }
      const nextCams = value.interpretation.camera_scope?.included_camera_ids ?? [];
      const nextExcl = value.interpretation.camera_scope?.excluded_camera_ids ?? [];
      if (
        !value.interpretation.conflicts?.includes("location") &&
        (nextCams.length > 0 && (nextCams.length < cameras.length || nextExcl.length > 0))
      ) {
        setArea(undefined);
        setCameraFilter(nextCams);
      } else if (value.interpretation.camera_scope?.basis === "conversation_refinement" && nextCams.length === cameras.length && !nextExcl.length) {
        setArea(undefined);
        setCameraFilter([]);
      }
      setFollowUp("");
    } catch (reason) {
      if (version === generation.current) setError(String(reason));
    } finally {
      planning.current = false;
      setBusy(false);
    }
  }
  const approving = useRef(false);
  async function reviewSupported() {
    const decision = result?.decision;
    if (!decision || approving.current || busy || dirty || expired || mapChanged || scopeChanged) return;
    approving.current = true;
    setBusy(true);
    setError("");
    try {
      const value = await api<Result>(
        '/v2/sites/' + siteId + '/search-plans/' + decision.draft_id + '/supported',
        "POST", { token: decision.token, omitted: decision.omitted }, photo.headers(),
      );
      accept(value);
      setContext(value.processing?.plan_id || "");
      setPending("Review scope");
    } catch (reason) {
      setError(String(reason));
      markDirty(true);
    } finally {
      setBusy(false);
      approving.current = false;
    }
  }
  function editSearch() {
    forgetReviews();
    setResult(undefined);
    setContext("");
    setPending("");
    setError("");
    document.getElementById(fieldId + "-prompt")?.focus();
  }
  const submitting = useRef(false);
  async function startSearch() {
    const plan = result?.processing?.plan_id;
    if (
      submitting.current || busy || requestId ||
      !siteId ||
      !plan ||
      !result?.processing?.can_submit ||
      dirty ||
      expired ||
      mapChanged ||
      scopeChanged
    )
      return;
    submitting.current = true;
    setBusy(true);
    setError("");
    setSearchResults(undefined);
    try {
      if (key.current.plan !== plan) key.current = {plan, value:crypto.randomUUID()};
      const response = await fetch(
        `/v2/sites/${siteId}/search-plans/${plan}/submit`,
        {
          method: "POST",
          headers: { "Idempotency-Key": key.current.value, ...photo.headers() },
        },
      );
      const data = await response.json().catch(() => ({}));
      if (response.status === 409 && typeof data.detail === "string" &&
          data.detail.startsWith("The search map setting changed.")) {
        setMapChanged(true);
      }
      if (!response.ok)
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : `Search could not start (${response.status})`,
        );
      submitted.current = {request:data.id,headers:photo.headers()};
      setRequestId(data.id);
      setRequestUrl(data.id);
      requestAnimationFrame(() => {
        const results = document.getElementById(fieldId + "-results");
        if (results?.getClientRects().length) results.scrollIntoView({ block: "start" });
      });
    } catch (reason) {
      setError(String(reason));
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }
  useEffect(() => {
    setResultIssue("");
    setPhase("");
    setIndexedOnly(Boolean(savedJourney));
    setIssues([]);
  }, [siteId, requestId]);

  useEffect(() => {
    if (!workspaceActive || !siteId || !requestId) return;
    let stopped = false;
    let active = false;
    let finished = false;
    let previous = 0;
    async function refresh() {
      if (active || stopped || finished) return;
      active = true;
      try {
        const status = await api<{
          prompt: string | null;
          interpretation?: Interpretation;
          status: string;
          evicted: number;
          index_changed?: boolean;
          indexed_only?: boolean;
          work_issues: { stage: string; state: string }[];
          work: SearchResults["progress"];
        }>(`/v2/sites/${siteId}/work-requests/${requestId}`);
        if (stopped) return;
        const counts = status.work;
        title(status.prompt || "");
        if (!savedJourney) setIndexedOnly(Boolean(status.indexed_only));
        saveScope(status.interpretation);
        setPhase(
          status.index_changed
            ? "index changed"
            : status.evicted
              ? "expired"
              : status.status,
        );
        setIssues(status.work_issues.map((i) => i.stage + " " + i.state));
        if (
          status.index_changed ||
          status.evicted ||
          ["paused", "cancelled", "failed"].includes(status.status)
        ) {
          finished = true;
          setSearchResults(undefined);
          return;
        }
        if (!counts) throw new Error("Search progress unavailable. Retry review.");
        if (counts.queued + counts.leased > 0) {
          setSearchResults((old) => ({
            ...old,
            status: "processing",
            progress: counts,
            results: old?.results ?? [],
          }));
          if (counts.complete <= previous) return;
        }
        // Share in-flight ranking across workspace changes. Later visits replay the saved IDs.
        if (liveResults.current?.request !== requestId) {
          const controller = new AbortController();
          const headers = submitted.current.request === requestId ? submitted.current.headers : {};
          const loadResults = async () => {
            const deadline = Date.now() + 180_000;
            for (;;) {
              try {
                return await api<SearchResults>(
                  `/v2/sites/${siteId}/search-requests/${requestId}/results`,
                  "GET", undefined, headers, controller.signal,
                );
              } catch (error) {
                if (!(error instanceof SearchStarting) || Date.now() >= deadline) throw error;
                setStartingFor(requestId);
                await new Promise<void>(resolve => {
                  const finish = () => {
                    window.clearTimeout(timer);
                    controller.signal.removeEventListener("abort", finish);
                    resolve();
                  };
                  const timer = window.setTimeout(finish, 2500);
                  controller.signal.addEventListener("abort", finish);
                  if (controller.signal.aborted) finish();
                });
                controller.signal.throwIfAborted();
              }
            }
          };
          const promise = loadResults().finally(() => {
            if (liveResults.current?.controller === controller) {
              liveResults.current = undefined;
              setStartingFor("");
              setWaitingFor("");
            }
          });
          liveResults.current = {request:requestId,promise,controller};
          setWaitingFor(requestId);
        }
        const completed = await liveResults.current.promise;
        if (!stopped) {
          previous = counts.complete;
          if (completed.status !== "processing") submitted.current={request:"",headers:{}};
          setResultIssue("");
          setSearchResults(completed);
          if (completed.status !== "processing") finished = true;
        }
      } catch (reason) {
        finished = true;
        if (!stopped) {
          setResultIssue(reason instanceof DOMException && reason.name === "AbortError"
            ? "Stopped waiting. Retry to reopen this search."
            : String(reason).replace(/^Error: /,""));
          setSearchResults(undefined);
        }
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
  }, [siteId, requestId, refreshId, workspaceActive]);

  const searchable = result?.processing?.coverage?.filter(row =>
    row.covered_seconds > 0 && plannedIds.includes(row.camera_id)) ?? [];
  const searchLabel = searchable.length === 1
    ? "Search " + (cameraNames.get(searchable[0].camera_id) ?? "1 camera")
    : "Search " + searchable.length + " cameras";
  return (
    <div className={"search-plan-page" + (journeyOpen && locked && indexedOnly ? " investigation-page" : "")}>
      <div hidden={journeyOpen && !!locked && indexedOnly}>
      <header className="search-plan-header">
        <a href={assigned ? "#my-recordings" : "/?site=" + siteId}>
          {" "}
          <ArrowLeft size={17} /> Cameras
        </a>
        <span>Indexed search</span>
      </header>
      <section className="search-plan-intro">
        <div className="search-plan-icon">
          <Search />
        </div>
        <div>
          <h1>Find a person</h1>
          <p>First review the cameras and times. Then choose Search to see matches.</p>
        </div>
      </section>
      {origin && !capture && <section className="paused-source" aria-label="Return to previous view">
        <div>
          <strong>Opened from {origin.label}</strong>
          <p>This investigation is kept separate from any previous Search draft.</p>
        </div>
        <button type="button" className="watch" onClick={() => {
          if (canReplaceReview()) origin.returnTo();
        }}>
          Return to {origin.label}
        </button>
      </section>}
      {reloaded && !capture && !attachment.ready && !requestId && (
        <p className="plan-note" role="status">
          After a page reload, temporary photos and paused-frame selections are cleared for privacy and must be reattached.
        </p>
      )}
      {capture && <section className="paused-source" aria-label="Playback reference">
        <div>
          {showOrigin && <strong>{capture.camera} / <time dateTime={capture.observed}>
            {formatSiteDateTimeWithMs(capture.observed, zone)}
          </time></strong>}
          <p>{showOrigin ? "Check the selected person. Choose when and where to search separately." :
            "Playback paused at your original position."}</p>
        </div>
        <button type="button" className="watch" onClick={() => {
          if (canReplaceReview()) capture.cancel();
        }}>
          {requestId ? "Return to playback" : "Cancel and return to playback"}
        </button>
      </section>}
      <form id={fieldId + "-builder"} className="prompt-form" onSubmit={submit} {...attachment.events}>
        <div className="person-question">
          <label htmlFor={fieldId + "-prompt"}>What are you looking for?</label>
          {attachment.trigger}
        </div>
        <textarea
          id={fieldId + "-prompt"}
          maxLength={2000}
          value={prompt}
          disabled={busy}
          onChange={(event) => {
            forgetReviews(); setPrompt(event.target.value);
            setContext("");
            setPending("");
            setMeridiem(undefined);
            resolve([]);
            setResult(undefined);
          }}
          placeholder={attachment.ready ? "Optional details, such as a red jacket or a location" : "Describe the person or share a photo. For example, someone in a red jacket."}
        />
        {attachment.panel}
        {needsPhoto && !attachment.ready && <div className="plan-note">Attach the photo again to rerun this search.
          {prompt.trim() && <button type="button" className="watch" onClick={()=>requirePhoto(false)}>Use text only</button>}
        </div>}
        <div className="scope-question">
          <strong>When should we look?</strong>
          {!from && !until && <span>Include a date and time in your description or choose below.</span>}
        </div>
        <div className="filter-actions">
          {picker("time")}
          {picker("location")}
          {!area && !cameraFilter.length && !coverageCamera && <span className="scope-hint">Location is optional.</span>}
          {coverageCamera && <button type="button" disabled={busy}
            aria-label={`Remove camera filter: ${cameraNames.get(coverageCamera) ?? "Camera selected in Coverage"}`}
            onClick={() => {
            setCoverageCamera("");
            changed("location");
          }}>{cameraNames.get(coverageCamera) ?? "Camera selected in Coverage"} &times;</button>}
          {(from || until) && (
            <button
              type="button"
              disabled={busy}
              aria-label={`Remove time filter: ${formatLocalInputDisplay(from, zone)} to ${formatLocalInputDisplay(until, zone)} ${zone}`}
              onClick={() => {
                setDay(""); setFrom("");
                setUntil("");
                changed("time");
              }}
            >
              {formatLocalInputDisplay(from, zone)} to {formatLocalInputDisplay(until, zone)} ({zone}) &times;
            </button>
          )}
          {!!cameraFilter.length && (
            <button type="button" className="watch" onClick={() => {
              setCameraFilter([]);
              changed("location");
            }}>Clear camera filter ({cameraFilter.length}) &times;</button>
          )}
          {area && (
            <button
              type="button"
              disabled={busy}
              aria-label={`Remove location filter: ${area.mode === "all"
                ? "All cameras"
                : area.mode + " - " + locations.filter((l) => area.ids.includes(l.id)).map((l) => l.name).join(", ")}`}
              onClick={() => {
                setArea(undefined);
                changed("location");
              }}
            >
              {area.mode === "all"
                ? "All cameras"
                : area.mode +
                  " - " +
                  locations
                    .filter((l) => area.ids.includes(l.id))
                    .map((l) => l.name)
                    .join(", ")}{" "}
              &times;
            </button>
          )}
        </div>
        {panel && !result && editor}
        {panel !== "time" && timing.error && <small className="time-error" role="alert">{timing.error}</small>}
        <div className="search-next">
          <button
            className="plan-button"
            disabled={busy || !!reviewBlocker}
            aria-describedby={reviewBlocker ? fieldId + "-blocked" : undefined}
          >
            <Search size={17} />
            {busy ? "Preparing review..." : "Review search"}
          </button>
          <a href={assigned ? "#assigned-coverage" : `/coverage?site=${siteId}`}>Check searchable coverage</a>
        </div>
        {reviewBlocker && <p id={fieldId + "-blocked"} role="status">{reviewBlocker}</p>}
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
          {backCount > 0 && <button className="watch" type="button" disabled={busy} onClick={() => {
            if (!canReplaceReview()) return;
            generation.current++;
            previous.current.pop()?.();
            setBackCount(previous.current.length);
          }}>Back to previous review</button>}
          <div className="result-title">
            <div>
              <h2 ref={reviewHeading} tabIndex={-1}>{requestId ? "Search submitted" : dirty || scopeChanged ? "Review changes" :
                result.status === "clarification" ? "A few details needed" :
                result.decision ? "Review what can be searched" :
                result.status === "unsupported" ? "This search is unavailable" :
                result.processing?.indexed_only ? "Review your search" :
                result.status.replaceAll("_", " ")}</h2>
            </div>
            <span className="status-pill">
              {result.interpretation.intent === "person_search"
                ? inputLabel(result.interpretation.input_mode)
                : result.interpretation.intent?.replaceAll("_", " ") ?? "Needs clarification"}
            </span>
          </div>
          {attachment.ready && <div className="photo-summary">{attachment.thumbnail}
            <p>{reviewText || "Selected person"}</p></div>}
          {!attachment.ready && !!reviewText.trim() && <p className="review-description">{reviewText}</p>}
          {result.processing?.indexed_only && !dirty && !scopeChanged && (
            <SearchSummary cameraNames={cameraNames} plan={result} zone={zone}>
              {!requestId && <>
                <p role="status">{result.processing.can_submit
                  ? "Nothing has run yet. Search will use only the available times below."
                  : result.processing.segment_count
                    ? "Resolve overlapping recordings in Setup before searching."
                    : "No searchable footage for this selection. Choose another time or check indexing."}</p>
                <div className="review-actions">
                  {result.processing.plan_id && result.processing.can_submit && searchable.length > 0 &&
                    <button type="button" className="plan-button start-search" onClick={startSearch}
                      disabled={busy || expired || mapChanged || !!timing.error}>
                      <Search size={17} />{searchLabel}
                    </button>}
                  <button className="watch" disabled={busy} onClick={editTime}>Edit time</button>
                  <button className="watch" disabled={busy} onClick={() => {
                    const details = scopeEditor.current;
                    if (!details) return;
                    details.open = true;
                    details.querySelector("summary")?.focus();
                    details.scrollIntoView({block:"center"});
                  }}>Change cameras</button>
                  <button className="watch" disabled={busy} onClick={editSearch}>Edit search</button>
                </div>
                {!result.processing.can_submit && panel !== "time" && available}
              </>}
            </SearchSummary>
          )}
          {!result.processing?.indexed_only && result.interpretation.appearance_phrase && (
            <p><strong>Appearance</strong> {result.interpretation.appearance_phrase}</p>
          )}
          {!!result.interpretation.omitted?.length && result.status !== "unsupported" && (
            <section className="plan-note warning" aria-label="Unsupported details">
              <strong>{result.interpretation.reduction_approved ? "Excluded from this search" : "Cannot verify"}</strong>
              <ul>{result.interpretation.omitted.map((detail, i) => <li key={i}>{detail}</li>)}</ul>
              {result.decision && <>
                <p>Keep {attachment.ready ? (result.interpretation.appearance_phrase ? "the photo and appearance" : "the photo") : "the appearance"} and your camera and time limits. Review coverage before starting.</p>
                <button type="button" className="plan-button" onClick={reviewSupported}
                  disabled={busy || dirty || expired || mapChanged || scopeChanged}>Search supported details</button>
              </>}
              {!requestId && <button type="button" className="watch" disabled={busy} onClick={editSearch}>Edit search</button>}
            </section>
          )}
          {result.interpretation.limitations?.map(item =>
            <p className="plan-note limitation" key={item}>{item}</p>
          )}
          {result.status === "unsupported" && <button type="button" className="watch" disabled={busy} onClick={editSearch}>Edit search</button>}
          {suggested && result.status === "clarification" && !dirty && (
            <div className="plan-note filter-actions">
              Suggested time in {zone} · {reviewRange(suggested.starts_at, suggested.ends_at, zone)}
              <button type="button" className="watch" disabled={busy} onClick={() => {
                setDay("");
                setExactWindow(undefined);
                setFrom(localInput(suggested.starts_at, zone));
                setUntil(localInput(suggested.ends_at, zone));
                resolve(old => [...new Set([...old, "time"])]);
                markDirty(true);
                openPanel("time");
              }}>Use and edit this time</button>
            </div>
          )}
          {result.interpretation.clarifications?.map((item) => {
            const field = /place|area|location/i.test(item)
              ? "location"
              : /time|date|days|window|AM or PM|clock|minutes|hour/i.test(item)
                ? "time"
                : "";
            return (
              <div className="plan-note filter-actions" key={item}>
                {item}
                {item.startsWith("Did you mean white?") && /\bwite\b/i.test(reviewText) &&
                  <button type="button" className="watch" disabled={busy} onClick={() => {
                    const corrected = reviewText.replace(/\bwite\b/gi, "white");
                    if (context && pending && pending !== "Review scope") {
                      setPending(corrected);
                      setFollowUp(corrected);
                    } else {
                      editSearch();
                      setPrompt(corrected);
                    }
                  }}>Use white</button>}
                {field === "time" && clockDate && /around twelve/i.test(reviewText) &&
                  (["00", "12"] as const).map(hour => (
                    <button key={hour} type="button" disabled={busy} onClick={() => {
                      setDay("");
                      setFrom(clockDate + "T" + hour + ":00");
                      setUntil("");
                      changed("time");
                      openPanel("time");
                    }}>Start at 12 {hour === "00" ? "AM" : "PM"}</button>
                  ))}
                {field === "time" && result.interpretation.prompt_window && (
                  <span>Prompt range {stamp(result.interpretation.prompt_window.starts_at, zone)} to {stamp(result.interpretation.prompt_window.ends_at, zone)}</span>
                )}
                {field && chooseField(field)}
                {item === "Is that time AM or PM?" && (["am", "pm"] as const).map(period => (
                  <button type="button" key={period} disabled={busy}
                    aria-pressed={meridiem === period}
                    onClick={() => { setMeridiem(period); changed("time"); }}>
                    Use {period.toUpperCase()}
                  </button>
                ))}
                {result.interpretation.conflicts?.includes(field) && (
                  <>
                    {(field !== "time" || result.interpretation.prompt_window) && <button
                      disabled={busy}
                      onClick={() => {
                        if (field === "time") {
                          const bounds = result.interpretation.prompt_window;
                          setDay("");
                          setFrom(localInput(bounds?.starts_at, zone));
                          setUntil(localInput(bounds?.ends_at, zone));
                        } else setArea(undefined);
                        changed(field);
                        if (field === "time") resolve(old => [...old, "time"]);
                      }}
                    >
                      Use prompt
                    </button>}
                    <button
                      disabled={busy}
                      onClick={() => {
                        resolve((old) => [...new Set([...old, field])]);
                        markDirty(true);
                      }}
                    >
                      Use selection
                    </button>
                  </>
                )}
              </div>
            );
          })}
          <div className="filter-actions">
            {!result.interpretation.clarifications?.length && result.interpretation.status !== "ready" && (
              <>
                {chooseField("time")}
                {chooseField("location")}
              </>
            )}
            {expired && <span>Review expired. Update before starting.</span>}
            {mapChanged && <span>Review the proposal under the current search map setting.</span>}
            {(dirty || expired || mapChanged || result.status === "clarification") && (
              <button
                form={fieldId + "-builder"}
                className="plan-button"
                disabled={
                  busy ||
                  (area && area.mode !== "all" && !area.ids.length)
                }
              >
                Update proposal
              </button>
            )}
          </div>
          {panel && editor}
          {(!!from !== !!until ||
            (area && area.mode !== "all" && !area.ids.length)) && (
            <p role="status">
              Complete both dates and choose at least one area or all cameras.
            </p>
          )}
          {dirty && (
            <p role="status">
              Filters changed. Update the proposal to recalculate indexed
              coverage.
            </p>
          )}
          {result.interpretation.warnings?.map((item) => (
            <p className="plan-note warning" key={item}>
              {item}
            </p>
          ))}
          {result.conversation && result.conversation.length > 0 && (
            <details className="conversation-history">
              <summary>Search conversation</summary>
              {result.conversation.map((turn, index) => (
                <p className={turn.role} key={`${index}-${turn.prompt}`}>
                  <strong>{turn.role === "user" ? "You" : "PersonReId"}</strong>
                  <span>{turn.prompt || "Selected photo"}</span>
                </p>
              ))}
            </details>
          )}
          {result.processing && (result.interpretation.sort === "earliest" || result.interpretation.sort === "latest") &&
            <p>{result.interpretation.sort === "earliest" ? "Earliest" : "Latest"} among matched candidates. Up to 768 relevant tracks are considered. Other sightings may be missing.</p>}
          {result.statistic && (
            <div className="coverage-summary">
              <h3>Observed person tracklets</h3>
              {result.interpretation.time_range && <p>{stamp(result.interpretation.time_range.starts_at,zone)} to {stamp(result.interpretation.time_range.ends_at,zone)}</p>}
              <p>
                <strong>{result.statistic.total_tracklets}</strong>
                <span>
                  {result.statistic.unit} across{" "}
                  {result.statistic.completed_tracking_segments} completed
                  tracking {result.statistic.completed_tracking_segments === 1 ? "segment" : "segments"}
                </span>
              </p>
              {result.statistic.leaders.length > 0 && (
                <p>
                  <strong>
                    {result.statistic.leaders.length === 1
                      ? (result.interpretation.fewest ? "Fewest observed tracklets" : "Most observed tracklets")
                      : (result.interpretation.fewest ? "Tied for fewest observed tracklets" : "Tied for most observed tracklets")}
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
                  not a zero-person result. Check background indexing in Setup.
                </p>
              )}
              {result.statistic.by_camera.map((item) => (
                <p key={item.camera_id}>
                  <strong>{item.camera}</strong>
                  <span>
                    {item.tracklets} tracklets ·{" "}
                    {item.completed_tracking_segments} processed {item.completed_tracking_segments === 1 ? "segment" : "segments"}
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
          {result.interpretation.status === "ready" && !result.statistic && (
            <>
              <details>
                <summary>Search details</summary>
                {result.processing && <p>Up to {result.interpretation.limit} sightings. The same person may appear more than once.</p>}
              <div className="interpretation-grid">
                <article>
                  <span>Person attributes</span>
                  <strong>
                    {result.interpretation.appearance_phrase || [
                      ...(result.interpretation.attributes?.colors ?? []),
                      ...(result.interpretation.attributes?.clothing ?? []),
                    ].join(", ") || (attachment.ready ? "Selected person" : "No appearance details specified")}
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
                    {result.interpretation.topology_revision
                      ? `Map revision ${result.interpretation.topology_revision}`
                      : "Map off"}
                  </strong>
                </article>
                <article>
                  <span>Time · {zone}</span>
                  <strong>
                    {localInput(
                      result.interpretation.time_range?.starts_at,
                      zone,
                    )}{" "}
                    –{" "}
                    {localInput(
                      result.interpretation.time_range?.ends_at,
                      zone,
                    )}
                  </strong>
                </article>
              </div>
              </details>
              {result.interpretation.camera_scope &&
                result.interpretation.intent !== "coverage_query" && (
                  <details className="scope-editor" ref={scopeEditor}>
                    <summary>Change cameras</summary>
                    <div className="scope-heading">
                      <h3>Review cameras</h3>
                      <span>{selected.length} camera(s)</span>
                    </div>
                    {result.processing &&
                      (scopeChanged ? (
                        <p className="plan-note">
                          Save the edited scope to refresh indexed coverage.
                        </p>
                      ) : result.processing.indexed_only ? (
                        <p>
                          {result.processing.segment_count ?? 0} indexed {result.processing.segment_count === 1 ? "segment" : "segments"} ready
                        </p>
                      ) : (
                        <ProcessingEstimate plan={result.processing} />
                      ))}
                    <div className="camera-checks">
                      {cameras.map((camera) => (
                        <label key={camera.id}>
                          <input
                            type="checkbox"
                            disabled={busy || dirty || result.interpretation.camera_scope?.excluded_camera_ids.includes(camera.id)}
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
                    <button
                      className="revise-button"
                      disabled={
                        busy ||
                        dirty ||
                        !selected.length ||
                        !result.processing?.plan_id
                      }
                      onClick={revise}
                    >
                      <SlidersHorizontal size={16} />
                      Save reviewed scope
                    </button>
                  </details>
                )}
              {!result.processing?.indexed_only && <details className="coverage-summary" id={fieldId + "-excluded-times"}>
                <summary>Coverage and excluded times</summary>
                <h3>
                  {result.processing?.indexed_only
                    ? "Indexed coverage"
                    : "Archive coverage"}
                </h3>
                {(result.processing?.coverage ?? result.coverage ?? [])
                  .length ? (
                  (result.processing?.coverage ?? result.coverage ?? []).map(
                    (item) => (
                      <div key={item.camera_id}>
                        <p>
                          <strong>
                            {cameraNames.get(item.camera_id) ?? item.camera_id}
                          </strong>
                          <span>
                            {item.covered_seconds} sec indexed &middot;{" "}
                            {item.missing_seconds} sec outside the index
                            {item.registered_seconds !== undefined && (
                              <>
                                {" "}
                                &middot; {item.registered_seconds} sec of
                                recording available
                              </>
                            )}
                          </span>
                        </p>
                        {item.searchable_intervals?.map((interval, i) => (
                          <p key={i}>Searchable from {stamp(interval.starts_at, zone)} to {stamp(interval.ends_at, zone)}</p>
                        ))}
                        {item.index_gaps?.length ? (
                          <details>
                            <summary>View gaps</summary>
                            <ul>
                              {item.index_gaps.map((gap, index) => (
                                <li key={index}>
                                  {stamp(gap.starts_at, zone)} to{" "}
                                  {stamp(gap.ends_at, zone)} &middot;{" "}
                                  {gap.reason.replaceAll("_", " ")}
                                </li>
                              ))}
                            </ul>
                          </details>
                        ) : null}
                      </div>
                    ),
                  )
                ) : (
                  <p>
                    No recording rows cover this proposed period. Confirm
                    archive discovery and camera channel mapping in Camera
                    registry.
                  </p>
                )}
              </details>}
              {result.message && !result.processing?.indexed_only && (
                <p className="execution-note">{result.message}</p>
              )}
              {scopeChanged && <p role="status">Save your camera changes above to review the updated search.</p>}
              {result.processing?.plan_id && !result.processing.indexed_only && !requestId && (
                <button
                  className="plan-button start-search"
                  disabled={
                    busy ||
                    !result.processing.can_submit ||
                    dirty ||
                    expired ||
                    mapChanged ||
                    scopeChanged ||
                    Boolean(requestId)
                  }
                  onClick={startSearch}
                >
                  <Search size={17} />
                  {"Run search"}
                </button>
              )}
            </>
          )}
            <form
              className="follow-up-form"
              onSubmit={(event) => refine(event)}
            >
              <label htmlFor={fieldId + "-follow-up"}>Refine this plan</label>
              <textarea
                id={fieldId + "-follow-up"}
                value={followUp}
                disabled={busy}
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
        <section id={fieldId + "-results"} className="plan-result live-results" aria-live="polite">
          <div className="result-title">
            <div>
              <p className="eyebrow">Archive search</p>
              <h2>
                {journeyOpen && activeLock?.journeyId ? "Saved journey"
                  : resultIssue ? (/expired/i.test(resultIssue) ? "Expired" : "Review unavailable")
                  : waitingFor === requestId ? "Searching indexed footage"
                  : searchResults?.status === "completed" && !searchResults.results.length ? "No matches"
                  : !phase && !searchResults ? "Loading review"
                  : reviewStatus(phase, phase === "expired", searchResults?.status === "partial_results",
                      searchResults ? searchResults.status !== "processing" : ["completed", "partial"].includes(phase))}
              </h2>
            </div>
            <span className="status-pill">{inputLabel(saved?.input_mode)}</span>
          </div>
          {waitingFor && waitingFor === requestId && <div className="plan-note" role="status">
            {startingFor === requestId ? "Starting search. This review will continue automatically when the model is ready." :
              "Checking matches. The first search may take longer while models load."}{" "}
            <button className="watch" onClick={() => {
              if (liveResults.current?.request === requestId) liveResults.current.controller.abort();
            }}>Stop waiting</button>
          </div>}
          {resultIssue && <div role="alert" className="plan-note">{resultIssue}{" "}
            {!/expired/i.test(resultIssue) && <button className="watch" onClick={()=>{setResultIssue("");setPhase("");refreshNow(n=>n+1);}}>Retry review</button>}
          </div>}
          <p>{reviewTitle}</p>
          {!!saved?.omitted?.length && (
            <p className="plan-note warning" role="status">
              Excluded from this search: {saved.omitted.join(", ")}.
            </p>
          )}
          {(saved?.sort === "earliest" || saved?.sort === "latest") && <p role="status">
            {saved.sort === "earliest" ? "Earliest" : "Latest"} among matched candidates. Up to 768 relevant tracks were considered. Other sightings may be missing.
          </p>}
          {saved?.input_mode && saved.input_mode !== "text" && <button type="button" className="watch" disabled={busy}
            onClick={()=>{
              if(!canReplaceReview())return;
              attachment.remove();setPrompt(reviewTitle);restore(saved);requirePhoto(true);
              document.getElementById(fieldId+"-prompt")?.focus();
            }}>Search again with a photo</button>}
          {searchResults?.saved_review && <p>Saved review. Showing the original order.</p>}
          {searchResults?.status==="partial_results" && <p>Partial coverage. Only searchable intervals are included.</p>}
          {searchResults && searchResults.status !== "processing" && <>
            <h3>{searchResults.results.length ? "Possible matches" : "No matches"}</h3>
            {searchResults.upper_color && !!searchResults.results.length && (
              <p>
                {searchResults.garment_check
                  ? <>Showing possible matches for a {searchResults.upper_color} {searchResults.garment_check}. {searchResults.garment_check === "hoodie" ? "Hoods can be hard to see." : ["shirt", "t-shirt"].includes(searchResults.garment_check) ? "Includes shirts and T-shirts." : "Includes jackets and coats."} Try “{searchResults.upper_color} top” for more results.</>
                  : <>Showing possible matches with {searchResults.upper_color} visible on the upper body. Lighting and overlapping people can affect this check.</>}
              </p>
            )}
            {!!searchResults.results.length && <p>Check the clip to confirm each sighting. Similarity scores rank possible matches.</p>}
          </>}
          {reviewTitle && (!saved?.input_mode || saved.input_mode==="text") && (
            <button
              className="watch"
              onClick={() => {
                attachment.remove();
                setPrompt(reviewTitle);
                restore(saved);
                setContext("");
                setResult(undefined);
                document.getElementById(fieldId+"-prompt")?.focus();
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
                onClick={() => {
                  attachment.remove();
                setPrompt(reviewTitle);
                  restore(saved);
                  setContext("");
                  setResult(undefined);
                  document.getElementById(fieldId+"-prompt")?.focus();
                }}
              >
                Replan indexed search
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
          {(phase === "expired" || phase === "index changed") && (
            <p>
              Indexed evidence changed or expired. Review a new search to check
              current coverage.
            </p>
          )}
          {issues.length > 0 && (
            <p role="alert">
              {issues.slice(0, 6).join(", ")}. Check the mapped source in Setup.
            </p>
          )}
          <details hidden={!searchResults?.coverage?.some(c => c.missing_seconds > 0)}>
            <summary>View gaps by camera</summary>
          {searchResults?.coverage
            ?.filter((c) => c.missing_seconds > 0)
            .map((c) => (
              <p key={c.camera_id}>
                {cameraNames.get(c.camera_id)} has {c.missing_seconds} seconds
                missing.
              </p>
            ))}
          </details>
          {searchResults?.status === "processing" && (
            <details>
              <summary>Processing details</summary>
            <p>
              {searchResults.progress?.complete ?? 0} of{" "}
              {searchResults.progress?.total ?? 0} jobs finished.{" "}
              {searchResults.progress?.leased ?? 0} in progress,{" "}
              {searchResults.progress?.queued ?? 0} waiting.{" "}
              {searchResults.progress?.leased
                ? "The counter advances when each job finishes. Keep the local worker running."
                : "Waiting for a worker. If this persists, check that the local archive worker is running."}{" "}
              Preliminary results can change.
            </p>
            </details>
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
                    Possible journey (time order) {group?.slice(-6)} /{" "}
                    {journey.map((m) => m.camera).join(" to ")}
                  </summary>
                  {journey.map((m) => (
                    <a key={m.media_id} href={"#" + fieldId + "-hit-" + m.media_id}>
                      {m.camera} {stamp(m.observed_at, zone)}
                    </a>
                  ))}
                </details>
              ) : null;
            })}
          {searchResults?.association && !searchResults.association.topology_revision && (
            <p className="plan-note">Map use was off for this search. Groups are based on appearance.</p>
          )}
          {!!searchResults?.association?.topology_revision && (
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
                {searchResults.garment_check
                  ? <>No clear {searchResults.upper_color} {searchResults.garment_check} match among the top candidates. Try “{searchResults.upper_color} top” to include other garments, or change the time range.</>
                  : searchResults.upper_color
                  ? <>No clear {searchResults.upper_color} upper-body colour was visible in the top candidates. Small or obscured images can be missed. Try removing the colour or changing the time range.</>
                  : "No matching person observations were returned from the indexed scope. Check coverage gaps and processing status."}
              </p>
            )}
          {!assigned && indexedOnly && !journeyOpen && (
            <SavedJourneys
              site={siteId}
              request={requestId}
              reload={journeysReload}
              zone={zone}
              open={(item) => lockSighting(item.reference, item.id)}
            />
          )}
          {locked && indexedOnly && !journeyOpen && (
            <button className="watch" id={fieldId + "-resume-journey"} onClick={() => {
              setJourneyOpen(true);
              requestAnimationFrame(() => {
                const panel = document.getElementById(fieldId + "-locked-person");
                panel?.focus({preventScroll: true});
                panel?.scrollIntoView({block: "start"});
              });
            }}>Resume locked journey</button>
          )}
          {!assigned && !journeyOpen && indexedOnly && !!searchResults?.results.length &&
            searchResults.status !== "processing" && !locked && (
              <div className="journey-start">
                <h3>Follow a person across cameras</h3>
                <p>Check the footage, then choose <strong>Lock person</strong> on a match. You can review other sightings and print the route.</p>
              </div>
            )}
          {!journeyOpen && !!searchResults?.results.length && (
            <div className="match-layout" role="group" aria-label="Result layout">
              {(["grid","list"] as const).map(mode => <button key={mode} type="button"
                aria-pressed={layout === mode} onClick={() => setLayout(mode)}>
                {mode === "grid" ? "Grid" : "List"}
              </button>)}
            </div>
          )}
          {!journeyOpen && !!searchResults?.results.length && <p className="match-order">
            <strong>{saved?.sort === "earliest" ? "Earliest first" : saved?.sort === "latest" ? "Latest first" : "Best match first"}</strong>
            {" · "}Scores compare matches within this search. They are not identity probabilities.
          </p>}
          <div className={layout === "grid" ? "match-grid" : "match-list"}>
          {!journeyOpen && searchResults?.results.map((match) => (
            <article
              id={fieldId + "-hit-" + match.media_id}
              className="match-card"
              key={match.media_id}
              tabIndex={-1}
            >
              <img
                src={`/v2/sites/${siteId}/search-requests/${requestId}/results/${match.media_id}/image`}
                alt={`Person crop from ${match.camera}`}
                loading="lazy"
              />
              <div>
                <strong>{match.camera_id && cameraLocations.has(match.camera_id)
                  ? `${match.camera} / ${cameraLocations.get(match.camera_id)}` : match.camera}</strong>
                <b className="match-score">Match score {match.similarity.toFixed(6)}</b>
                <time dateTime={match.observed_at}>{stamp(match.observed_at, zone)}</time>
                <Watch
                  site={siteId}
                  id={match.revision_id}
                  start={match.recording_start}
                  end={match.recording_end}
                  at={match.observed_at}
                  label={match.camera}
                  zone={site?.timezone || "UTC"}
                />
                {!assigned && indexedOnly && searchResults.status !== "processing" && (
                  <button
                    className="watch journey-primary"
                    type="button"
                    disabled={locked?.media_id === match.media_id}
                    onClick={() => lockSighting(match)}
                  >
                    <LockKeyhole size={16} aria-hidden="true" />
                    {locked?.media_id === match.media_id
                      ? "Person locked"
                      : locked
                        ? "Use as locked sighting"
                        : "Lock person"}
                  </button>
                )}
                <details>
                <summary>Why this result?</summary>
                <p>Higher scores indicate closer matches to your search. Check the footage to confirm each sighting.</p>
                <span>{searchResults.input_mode==="combined"?"Combined ranking score":"Cosine similarity"} {match.similarity.toFixed(4)}</span>
                <span>
                  Detection confidence{" "}
                  {match.evidence.confidence?.toFixed(2) ?? "unavailable"} (person detected in the frame)
                </span>
                <span>
                  Appearance group{" "}
                  {match.appearance_group?.slice(-6) ?? "unavailable"}
                  {match.topology_group && ` · Topology group ${match.topology_group.slice(-6)}`}
                </span>
                </details>
              </div>
            </article>
          ))}
          </div>
          {searchResults?.ranking && <details><summary>Ranking details</summary><small>{searchResults.ranking}</small></details>}
        </section>
      )}
      </div>
      {journeyOpen && locked && indexedOnly && resultIssue && <p role="status">
        {resultIssue} The journey can be reviewed separately.
      </p>}
          {locked &&
            indexedOnly &&
            (activeLock?.journeyId ||
              (searchResults && searchResults.status !== "processing")) && (
              <div hidden={!journeyOpen}>
                <JourneyReview
                panelId={fieldId + "-locked-person"}
                key={requestId + ":" + locked.media_id + ":" + journeyInstance}
                site={siteId}
                request={requestId}
                reference={locked}
                zone={zone}
                cameraNames={cameraNames}
                cameraLocations={cameraLocations}
                active={journeyOpen}
                onDirty={setReviewDirty}
                backToResults={returnToResults}
                savedId={activeLock?.journeyId}
                originalScope={
                  saved?.time_range && saved.camera_scope
                    ? {
                        starts_at: saved.time_range.starts_at,
                        ends_at: saved.time_range.ends_at,
                        camera_ids: saved.camera_scope.included_camera_ids,
                      }
                    : undefined
                }
                onSaved={(id) => {
                  lockSighting(locked, id, false);
                  setJourneysReload((value) => value + 1);
                }}
                unlock={() => { lockSighting(); returnToResults(); }}
                />
              </div>
            )}

    </div>
  );
}
