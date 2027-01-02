import { formatSearchablePercent, formatSiteDateTime } from "./ui-format";
import { useWorkspaceActive } from "./workspace-active";
import { createContext, useContext, type ReactNode, useEffect, useRef, useState, type FormEvent } from "react";
import "./archive-operations.css";

type Camera = { id: string; name: string };
const stageLabels = {
  tracking: "Detecting and tracking people",
  appearance: "Preparing photo search",
  semantic: "Preparing text search",
};
type Stage = keyof typeof stageLabels;
type Samples = Partial<Record<Stage, { count: number; elapsed: number; footage: number }>>;
type ProgressSnapshot = {
  current: {
    camera_id: string;
    camera: string;
    stage: Stage;
    starts_at: string;
    ends_at: string;
    elapsed: number;
    finished: Partial<Record<Stage, number>> | null;
  }[];
  timings: Samples;
  cameras: Record<string, Samples>;
};

function elapsedTime(seconds: number) {
  const value = Math.round(seconds);
  if (seconds < 0.5) return "<1s";
  if (value < 60) return value + "s";
  const minutes = Math.floor(value / 60);
  const hours = Math.floor(minutes / 60);
  return (hours ? hours + "h " : "") + minutes % 60 + "m " + value % 60 + "s";
}

function StageTimes({ samples }: { samples?: Samples }) {
  return <ul className="stage-times">
    {(Object.keys(stageLabels) as Stage[]).map(stage => {
      const sample = samples?.[stage];
      return <li key={stage}>
        <span>{stageLabels[stage]}</span>
        {sample && sample.footage > 0 && sample.elapsed > 0
          ? <div><b>{elapsedTime(sample.elapsed)}</b>
            <small>{sample.count} {sample.count === 1 ? "segment" : "segments"} &middot; {elapsedTime(60 * sample.elapsed / sample.footage)} per video minute</small>
          </div>
          : <small>No samples available</small>}
      </li>;
    })}
  </ul>;
}

function CurrentJob({ job, zone, checked, stale }: {
  job: ProgressSnapshot["current"][number];
  zone: string;
  checked: Date;
  stale: boolean;
}) {
  const [now, setNow] = useState(Date.now);
  const active = useWorkspaceActive();
  useEffect(() => {
    if (!active || stale) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active, stale]);
  const clock = (iso: string) => new Date(iso).toLocaleTimeString("en-GB", {timeZone: zone});
  const age = Math.max(0, (now - checked.getTime()) / 1000);
  const outdated = stale || age > 30;
  const completed = Object.keys(job.finished ?? {}).length;
  return <div className="index-live-job">
    <div>
      <strong>{job.camera} &middot; {stageLabels[job.stage]}</strong>
      <small>{clock(job.starts_at)} to {clock(job.ends_at)} &middot; {zone}</small>
    </div>
    <span>{outdated ? "Waiting for update" : elapsedTime(job.elapsed + age) + " elapsed"}</span>
    <details className="index-live-steps">
      <summary>Current segment &middot; {completed} of 3 steps done</summary>
      <ol className="index-stage-list" aria-label="Current segment steps">
        {(Object.keys(stageLabels) as Stage[]).map(stage => {
          const seconds = job.finished?.[stage];
          const status = job.stage === stage ? (outdated ? "Last reported" : "Running")
            : seconds !== undefined ? "Done" : "Waiting";
          return <li key={stage} data-status={status}>
            {stageLabels[stage]} <b>{status}{seconds !== undefined && " in " + elapsedTime(seconds)}</b>
          </li>;
        })}
      </ol>
    </details>
  </div>;
}

type Workspace = {
  progress?: ProgressSnapshot;
  archive: { starts_at: string | null; ends_at: string | null };
  paused: boolean;
  registering: boolean;
  workers: { recent_workers: number; last_seen: string | null };
  volume: { free_bytes: number | null; reserve_bytes: number; paused: boolean };
};
type Schedule = {
  id: string;
  camera_id: string;
  camera: string;
  automatic: boolean;
  state: string;
  start_after: string;
  end_before: string;
  jobs: number;
  done: number;
  backlog: number;
  queued: number;
  running: number;
  failed: number;
  oldest_pending: string | null;
  last_error: string | null;
  last_completion: string | null;
};
type CameraCoverage = {
  camera_id: string;
  name: string;
  root: string | null;
  paused: boolean;
  reset_held?: boolean;
  eligible_seconds: number;
  searchable_seconds: number;
  gap_seconds: number;
  latest_searchable: string | null;
  latest_searchable_start?: string | null;
  source_unavailable: boolean;
};
type Selection = {
  camera_ids: string[];
  start: string;
  end: string | null;
  timezone: string;
};
type Preview = {
  review_key: string;
  can_start: boolean;
  ongoing: boolean;
  review_end: string;
  jobs: { cached: number; shared: number; to_queue: number };
  estimate: { new_work_seconds: number; baseline_stages: string[] };
  issues: { camera_id: string; message: string }[];
  coverage: {
    camera_id: string;
    registered_seconds: number;
    covered_seconds: number;
    index_gaps: { starts_at: string; ends_at: string; reason: string }[];
  }[];
};

export async function operationsApi<T>(
  url: string,
  method = "GET",
  body?: object,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch(url, {
    signal,
    method,
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok)
    throw new Error(
      typeof result.detail === "string"
        ? result.detail
        : (result.detail?.[0]?.msg ?? `Request failed (${response.status}).`),
    );
  return result;
}
export function storageSize(bytes: number | null | undefined) {
  if (bytes == null) return "Unavailable";
  const units =
    bytes >= 1024 ** 3
      ? ([1024 ** 3, "GiB"] as const)
      : ([1024 ** 2, "MiB"] as const);
  return `${(bytes / units[0]).toLocaleString(undefined, { maximumFractionDigits: 2 })} ${units[1]}`;
}
const local = (value: string, timeZone: string) =>
  new Date(value)
    .toLocaleString("sv-SE", { timeZone, hour12: false })
    .replace(" ", "T");
const minutes = (seconds: number) =>
  `${(seconds / 60).toLocaleString(undefined, { maximumFractionDigits: 1 })} min`;
function duration(seconds: number) {
  if (seconds >= 3600) return `${(seconds / 3600).toLocaleString(undefined, {maximumFractionDigits: 1})} h`;
  return seconds >= 60 ? minutes(seconds) : `${Math.round(seconds)} sec`;
}
function percent(ready: number, eligible: number) {
  return eligible ? Math.min(100, Math.floor(100 * ready / eligible)) : 0;
}
const gapLabels: Record<string, string> = {
  unavailable: "No readable recording",
  unindexed: "Ready to index",
  pending: "Awaiting indexing",
  failed: "Indexing failed",
  expired: "Index expired",
};

type Snapshot = {
  workspace?: Workspace;
  rows: Schedule[];
  coverage?: CameraCoverage[];
  checkedAt?: Date;
  pollError: string;
};

function describeIndex({workspace, rows, coverage, pollError}: Snapshot) {
  if (pollError) return workspace ? "Status stale. Reconnecting" : "Status unreachable. Retrying";
  if (!workspace) return "Checking indexing";
  if (workspace.paused) return rows.some(row => row.running > 0)
    ? "Pausing after the current job" : "Paused for this site";
  if (workspace.volume.paused) return "Waiting for disk space";
  if (rows.some(row => row.state === "failed")) return "Indexing needs attention";
  const waiting = coverage?.filter(camera => camera.eligible_seconds > camera.searchable_seconds);
  if (waiting?.length && waiting.every(camera => camera.paused || camera.reset_held))
    return "Remaining cameras paused";
  if (coverage?.some(camera => camera.source_unavailable)) return "Recording folder offline";
  const scheduled = rows.some(row => row.state === "active");
  if (!scheduled && rows.some(row => row.state === "paused")) return "Schedules paused";
  if (!scheduled && waiting?.length) return "No active schedule";
  if (!workspace.workers.recent_workers) return "Processor offline";
  if (workspace.progress?.current.length || rows.some(row => row.running)) return "Indexing now";
  if (rows.some(row => row.state === "active" && (row.queued || row.backlog))) return "Queued";
  return "Idle";
}

function estimateTime({workspace, rows, coverage, pollError}: Snapshot) {
  if (pollError) return { reason: "Estimate unavailable until status refreshes." };
  if (!workspace || workspace.paused || workspace.registering || workspace.volume.paused ||
      workspace.workers.recent_workers !== 1 || !workspace.progress?.current.length ||
      rows.some(row => row.state === "failed")) return { reason: "Waiting for steady processing on one worker to estimate time." };
  const pending = coverage?.filter(camera => camera.searchable_seconds < camera.eligible_seconds);
  if (!pending?.length || pending.some(camera => camera.paused || camera.reset_held ||
    camera.source_unavailable || !rows.some(row => row.camera_id === camera.camera_id &&
      row.state === "active" && (row.running || row.queued || row.backlog) &&
      Date.parse(row.start_after) <= Date.parse(workspace.archive.starts_at!) &&
      Date.parse(row.end_before) >= Date.parse(workspace.archive.ends_at!)))) {
    return { reason: "Time estimate needs an active schedule covering all remaining footage." };
  }
  let rate = 0;
  for (const stage of Object.keys(stageLabels) as Stage[]) {
    const sample = workspace.progress.timings[stage];
    if (!sample || sample.count < 3 || !(sample.footage > 0 && sample.elapsed > 0))
      return { reason: "Estimating time needs three recent samples per stage." };
    rate += sample.elapsed / sample.footage;
  }
  const seconds = pending.reduce((total, camera) =>
    total + camera.eligible_seconds - camera.searchable_seconds, 0);
  return { value: "Estimated time left: about " + elapsedTime(rate * seconds) +
    " on one worker. Partial segments can finish sooner." };
}

const emptyFeed: Snapshot = {rows: [], pollError: ""};
export const IndexFeed = createContext({...emptyFeed, status: "", estimate: {} as { value?: string; reason?: string }, refresh: () => {}});
export function IndexFeedProvider({site, children}: {site: string; children: ReactNode}) {
  const [snapshot, setSnapshot] = useState<Snapshot>(emptyFeed);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!site) return;
    const url = "/v2/sites/" + site + "/indexing-schedules";
    let disposed = false;
    let timer: number;
    let controller: AbortController;
    async function poll() {
      controller = new AbortController();
      const timeout = window.setTimeout(() => controller.abort(), 12000);
      try {
        const [workspace, rows, coverage] = await Promise.all([
          operationsApi<Workspace>(url + "/workspace", "GET", undefined, controller.signal),
          operationsApi<Schedule[]>(url, "GET", undefined, controller.signal),
          operationsApi<{cameras: CameraCoverage[]}>(url + "/coverage", "GET", undefined, controller.signal),
        ]);
        if (!disposed) setSnapshot({workspace, rows, coverage: coverage.cameras,
          checkedAt: new Date(), pollError: ""});
      } catch {
        controller.abort();
        if (!disposed) setSnapshot(old => ({...old, pollError: "Check the server connection. Retrying automatically."}));
      } finally {
        window.clearTimeout(timeout);
        if (!disposed) timer = window.setTimeout(poll, 5000);
      }
    }
    void poll();
    return () => {
      disposed = true;
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [site, revision]);
  return <IndexFeed.Provider value={{...snapshot, status: describeIndex(snapshot),
    estimate: estimateTime(snapshot), refresh: () => setRevision(value => value + 1)}}>
    {children}
  </IndexFeed.Provider>;
}

export function IndexIndicator({site}: {site: string}) {
  const {coverage, status, pollError, workspace, rows} = useContext(IndexFeed);
  const eligible = coverage?.reduce((sum, row) => sum + row.eligible_seconds, 0) ?? 0;
  const ready = coverage?.reduce((sum, row) => sum + row.searchable_seconds, 0) ?? 0;
  const complete = !workspace?.registering && !(workspace?.progress?.current.length) &&
    !rows.some(row => row.state === "active" && (row.running || row.queued || row.backlog));
  const job = workspace?.progress?.current[0];
  const summary = status === "Indexing now" && job && !pollError
    ? job.camera + " / " + stageLabels[job.stage] + " / " + elapsedTime(job.elapsed) +
      " / " + Object.keys(job.finished ?? {}).length + " of 3 done"
    : status;
  return <a className="index-indicator" title={summary + " - Open indexing in Setup"}
    href={"/registry?site=" + site + "#indexing"}>
    {eligible > 0 && <b>{formatSearchablePercent(ready, eligible, complete)} </b>}
    {summary}
  </a>;
}

export function IndexingPanel({
  site,
  zone,
  cameras, editCamera, assignLocations,
}: {
  editCamera:(id:string)=>void;
  assignLocations:(ids:string[])=>void;
  site: string;
  zone: string;
  cameras: Camera[];
}) {
  const url = `/v2/sites/${site}/indexing-schedules`;
  const { workspace, rows, coverage, checkedAt, pollError, refresh, status, estimate } = useContext(IndexFeed);
  const [cameraFilter, setCameraFilter] = useState("All");
  const [cameraPage, setCameraPage] = useState(0);
  const [bulkMode, setBulkMode] = useState(false);
  const [cameraQuery, setCameraQuery] = useState("");
  const [cameraSelection, setCameraSelection] = useState<string[]>([]);
  const [selected, setSelected] = useState(cameras.map((camera) => camera.id));
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [mode, setMode] = useState<"fixed" | "ongoing">("fixed");
  const [ready, setReady] = useState<{
    preview: Preview;
    selection: Selection;
  }>();
  const [action, setAction] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const initialRangeLoaded = useRef(false);
  const name = (id: string) =>
    cameras.find((camera) => camera.id === id)?.name ?? "Camera";
  const stamp = (value: string) => formatSiteDateTime(value, zone);

  useEffect(() => {
    if (!workspace) return;
    if (!initialRangeLoaded.current && workspace.archive.starts_at && workspace.archive.ends_at) {
      initialRangeLoaded.current = true;
      const latest = Date.parse(workspace.archive.ends_at);
      const begin = Math.max(
        Date.parse(workspace.archive.starts_at),
        latest - 86400000,
      );
      setStart(
        (value) => value || local(new Date(begin).toISOString(), zone),
      );
      setEnd((value) => value || local(workspace.archive.ends_at!, zone));
    }
  }, [workspace, zone]);

  function update(task: () => void) {
    task();
    setReady(undefined);
    setError("");
    setMessage("");
  }
  async function run(label: string, task: () => Promise<void>) {
    setAction(label);
    setError("");
    setMessage("");
    try {
      await task();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setAction("");
    }
  }
  function review(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const selection = {
      camera_ids: selected,
      start,
      end: mode === "fixed" ? end : null,
      timezone: zone,
    };
    setReady(undefined);
    void run("Reviewing", async () => {
      const preview = await operationsApi<Preview>(
        url + "/preview",
        "POST",
        selection,
      );
      setReady({ preview, selection });
    });
  }
  function schedule() {
    if (!ready?.preview.can_start) return;
    const { preview, selection } = ready;
    void run("Scheduling", async () => {
      const batch = await operationsApi<Schedule[]>(url + "/batch", "POST", {
        ...selection,
        review_key: preview.review_key,
      });
      setReady(undefined);
      setMessage(
        `Scheduled indexing for ${batch.length} camera${batch.length === 1 ? "" : "s"}.`,
      );
      refresh();
    });
  }
  function control(row: Schedule, command: "pause" | "resume" | "stop") {
    if (
      command === "stop" &&
      !window.confirm(
        `Remove the schedule for ${row.camera}? Existing indexed results stay available under the storage policy.`,
      )
    )
      return;
    void run(command, async () => {
      await operationsApi(url + "/" + row.id + "/" + command, "POST");
      setReady(undefined);
      refresh();
      setMessage(`${row.camera} schedule updated.`);
    });
  }
  function changePause(paused: boolean, ids?: string[]) {
    void run(paused ? "Pausing" : "Resuming", async () => {
      if (ids) {
        await operationsApi(url + "/pause-cameras", "PUT", { paused, camera_ids: ids });
        setMessage(paused ? "Selected cameras paused. Their searchable footage is still available." :
          "Selected cameras enabled. Processing resumes when site indexing is on.");
      } else {
        await operationsApi(url + "/pause-site", "PUT", { paused });
        setMessage(paused ? "Site indexing paused. Work already running can finish." :
          "Site indexing resumed for enabled cameras.");
      }
      refresh();
    });
  }

  const active = rows.filter((row) => row.state !== "completed");
  const completed = rows.filter((row) => row.state === "completed");
  const preview = ready?.preview;
  const eligibleSeconds = coverage?.reduce((total, row) => total + row.eligible_seconds, 0) ?? 0;
  const searchableSeconds = coverage?.reduce((total, row) => total + row.searchable_seconds, 0) ?? 0;
  const readyCameras = coverage?.filter(row => row.searchable_seconds > 0) ?? [];
  const firstReady = readyCameras.find(row => row.latest_searchable_start && row.latest_searchable);
  function searchInterval(camera: CameraCoverage) {
    const {latest_searchable_start: from, latest_searchable: end} = camera;
    if (pollError || !from || !end || !camera.searchable_seconds) return null;
    // Adjacent segments merge into a range, potentially spanning many days.
    const start = Date.parse(end)-Date.parse(from) > 300000
      ? new Date(Date.parse(end)-300000).toISOString() : from;
    const params = new URLSearchParams({site, camera:camera.camera_id, start, end});
    return <a className="watch" href={"/investigate?"+params}>
      Search {cameraLabel(camera)} · {stamp(start)} – {stamp(end)}
    </a>;
  }
  const gapSeconds = coverage?.reduce((total, row) => total + row.gap_seconds, 0) ?? 0;
  const working = new Set(workspace?.progress?.current.map(job => job.camera_id));
  for (const row of active) if (row.running) working.add(row.camera_id);
  const filtered = coverage?.filter(row => {
    if (cameraFilter === "Active") return !pollError && working.has(row.camera_id);
    if (cameraFilter === "Paused") return row.paused || row.reset_held;
    if (cameraFilter === "Ready") return row.eligible_seconds > 0 && row.searchable_seconds >= row.eligible_seconds;
    if (cameraFilter === "Remaining") return row.eligible_seconds > row.searchable_seconds;
    return true;
  }).filter(row => row.name.toLowerCase().includes(cameraQuery.trim().toLowerCase())) ?? [];
  const selection = cameraSelection.filter(id => coverage?.some(row => row.camera_id === id));
  const pageSize = 8;
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const page = Math.min(cameraPage, pages - 1);
  const visibleCameras = filtered.slice(page * pageSize, (page + 1) * pageSize);
  const inactive = coverage?.filter(camera=>camera.eligible_seconds>camera.searchable_seconds &&
    !camera.paused && !camera.reset_held && !camera.source_unavailable &&
    !active.some(row=>row.camera_id===camera.camera_id)) ?? [];

  const running = active.reduce((sum, row) => sum + row.running, 0);
  const processing = active.filter(row => row.running > 0 && !workspace?.progress);
  const finishedSteps = active.reduce((sum, row) => sum + row.done, 0);
  const outstanding = active.reduce((sum, row) => sum + row.backlog, 0);
  const remainingSeconds = Math.max(0, eligibleSeconds - searchableSeconds);
  const isScheduled = active.some(row => row.state === "active");
  const lastActivity = rows.flatMap(row => row.last_completion ? [row.last_completion] : [])
    .sort((a, b) => Date.parse(b) - Date.parse(a))[0];
  const offlineFolders = coverage?.filter(row => row.source_unavailable).length ?? 0;
  const labels = new Map(coverage?.map(camera => [camera.camera_id, cameraLabel(camera)]));

  function cameraStatus(camera: CameraCoverage) {
    if (pollError) return "Last known coverage";
    const schedules = active.filter(row => row.camera_id === camera.camera_id);
    if (camera.reset_held) return "Index cleared";
    if (camera.paused || workspace?.paused) return schedules.some(row => row.running > 0)
      ? "Finishing current work" : "Paused";
    if (camera.source_unavailable) return "Folder unavailable";
    if (schedules.some(row => row.state === "failed")) return "Needs attention";
    if (!camera.eligible_seconds) return workspace?.registering ? "Connecting recordings" : "No eligible footage";
    if (camera.searchable_seconds >= camera.eligible_seconds) return "Up to date";
    if (!schedules.length) return "No active schedule";
    if (schedules.every(row => row.state === "paused")) return "Schedule paused";
    if (workspace?.volume.paused) return "Paused for low space";
    if (workspace && !workspace.workers.recent_workers) return "Processor offline";
    const current = workspace?.progress?.current.find(job => job.camera_id === camera.camera_id);
    if (current && !pollError) return stageLabels[current.stage];
    if (schedules.some(row => row.running > 0)) return schedules.some(row => row.done > 0)
      ? "Preparing" : "Preparing first segment";
    if (schedules.some(row => row.state === "active")) return "Waiting in line";
    return "Waiting for eligible footage";
  }
  function cameraLabel(camera: CameraCoverage) {
    if (!coverage?.some(other => other.camera_id !== camera.camera_id && other.name === camera.name))
      return camera.name;
    const duplicate = coverage.some(other => other.camera_id !== camera.camera_id &&
      other.name === camera.name && other.root === camera.root);
    return camera.name + " · " + (camera.root || camera.camera_id) +
      (duplicate && camera.root ? " · " + camera.camera_id.slice(0, 8) : "");
  }
  function scheduleRow(row: Schedule) {
    return (
      <article className="ops-card" key={row.id}>
        <div className="ops-line">
          <strong>{labels.get(row.camera_id) ?? row.camera}{row.automatic ? " · Automatic indexing" : ""}</strong>
          <span className="ops-pill">{row.state}</span>
        </div>
        <p>
          {stamp(row.start_after)} to{" "}
          {row.end_before.startsWith("9999")
            ? "ongoing"
            : stamp(row.end_before)}
        </p>
        <p>
          {row.done} jobs finished · {row.running} running · {row.queued} queued
          · {row.failed} failed
        </p>
        {row.backlog > 0 && (
          <p>
            {row.backlog} {row.backlog === 1 ? "segment" : "segments"} outstanding
            {row.oldest_pending &&
              ` · Oldest begins ${stamp(row.oldest_pending)}`}
          </p>
        )}
        {row.last_completion && (
          <small>
            Latest scheduled segment completed {stamp(row.last_completion)}
          </small>
        )}
        {row.last_error && <p role="alert">{row.last_error}</p>}
        {row.state === "failed" && <small>
          Check the recording and the worker's access to it. After fixing the cause,
          choose Resume to retry unfinished work. Ready footage stays searchable.
        </small>}
        <div className="ops-line">
          {!row.automatic && row.state === "active" && (
            <button
              type="button"
              disabled={!!action}
              onClick={() => control(row, "pause")}
            >
              Pause
            </button>
          )}
          {(row.state === "failed" || (!row.automatic && row.state === "paused")) && (
            <button
              type="button"
              disabled={!!action}
              onClick={() => control(row, "resume")}
            >
              Resume
            </button>
          )}
          {!row.automatic && row.state !== "completed" && (
            <button
              type="button"
              disabled={!!action}
              onClick={() => control(row, "stop")}
            >
              Remove schedule
            </button>
          )}
        </div>
      </article>
    );
  }
  if (workspace && !cameras.length && !coverage?.length && !workspace.registering && !error && !pollError && !rows.length && !workspace.volume.paused && !workspace.paused && !message) {
    return <section className="archive-ops" id="indexing">
      <h2>Background indexing</h2>
      <p>After you connect recordings, we prepare them for search here.</p>
    </section>;
  }
  return (
    <section className="archive-ops" id="indexing">
      <div className="ops-line">
        <h2>Background indexing</h2>
        <a href={`/storage?site=${site}`}>Storage</a>
      </div>
      <div className="ops-card index-overview">
        <div className="ops-line">
          <div>
            <h3>{!coverage ? "Checking coverage" : !eligibleSeconds ? (workspace?.registering ? "Registering recordings" : "No footage ready to index") :
              formatSearchablePercent(
                searchableSeconds,
                eligibleSeconds,
                !workspace?.registering && !(workspace?.progress?.current.length) &&
                  !active.some(row => row.running || row.queued || row.backlog),
              )}</h3>
            {coverage && !eligibleSeconds && !workspace?.registering &&
              <p>Check <a href="#archive-folder">recording folders</a> for connection errors and confirm the recording dates.</p>}
            {eligibleSeconds > 0 && <p>Ready for search · {duration(searchableSeconds)} out of {duration(eligibleSeconds)}</p>}
            <p className="indexStatus" role="status"><strong>Indexing status</strong> {status}</p>
            {!pollError && coverage && !searchableSeconds && (workspace?.registering || eligibleSeconds > 0) &&
              <p>{status === "Processor offline" ? "Start the local worker to prepare footage for search." :
                "Search opens after the first section finishes tracking, photo and text preparation."}
                {" "}You can leave Setup and return to check progress.</p>}
            {!pollError && firstReady && <div className="indexReady">
              <strong>{readyCameras.length} of {coverage?.length} cameras have searchable footage</strong>
              {searchInterval(firstReady)}
            </div>}

            {remainingSeconds > 0 && <small>{duration(remainingSeconds)} of footage still to index</small>}
            {remainingSeconds > 0 && estimate.value && <small>{estimate.value}</small>}
            {eligibleSeconds > 0 && <a href={"/coverage?site=" + site}>See searchable times by camera</a>}
          </div>
          {workspace && <div className="index-actions" role="group" aria-label="Site indexing controls">
            <button type="button" disabled={!!action || !!pollError}
              onClick={() => changePause(!workspace.paused)}>
              {workspace.paused ? "Resume all" : "Pause all"}
            </button>
          </div>}
        </div>
        {eligibleSeconds > 0 && <progress aria-label="Searchable archive coverage"
          value={searchableSeconds} max={eligibleSeconds}/>}
        {coverage && coverage.some(camera => camera.paused) &&
          <p>{coverage.filter(camera => camera.paused).length} of {coverage.length} cameras paused</p>}
        {pollError && <button type="button" onClick={refresh}>Retry connection</button>}
        {workspace?.progress && checkedAt && <div className="index-live">
          {workspace.progress.current.map(job => <CurrentJob job={job} zone={zone}
            key={job.camera_id + job.starts_at + job.ends_at} checked={checkedAt} stale={!!pollError || !workspace.workers.recent_workers} />)}
          <details>
            <summary>Processing speed by stage</summary>
            <small>Sample totals across cameras with matching model versions. Each rate uses total time divided by video minutes, up to 12 completed steps per stage from the last 24 hours.</small>
            <StageTimes samples={workspace.progress.timings} />
          </details>
        </div>}
        {processing.map(row => <strong key={row.id}>
          {row.camera} · {row.done} of {row.jobs} processing steps complete on this schedule
        </strong>)}
        {isScheduled && remainingSeconds > 0 && !workspace?.paused && !workspace?.volume.paused &&
          <details className="index-extra"><summary>Why does progress take time?</summary>
            <p>{duration(remainingSeconds)} of video still needs processing. Each section becomes searchable after tracking, photo and text preparation finish.</p>
          </details>}
        {inactive.length>0 && !workspace?.paused && <div className="indexRecovery">
          <p>{inactive.length} {inactive.length===1?"camera has":"cameras have"} recordings waiting. Choose when to index them.</p>
          <button type="button" disabled={!!action} onClick={event=>{
            update(()=>{setSelected(inactive.map(camera=>camera.camera_id));setMode("fixed");});
            const editor=event.currentTarget.closest("section")?.querySelector("details.schedule-editor");
            if(editor instanceof HTMLDetailsElement){
              editor.open=true;editor.scrollIntoView({block:"center"});
            }
          }}>Choose indexing range</button>
        </div>}
        <details className="index-extra">
          <summary>Queue and last update</summary>
          {remainingSeconds > 0 && !workspace?.paused && estimate.reason && <small>{estimate.reason}</small>}
          {checkedAt && <small>Last successful update {stamp(checkedAt.toISOString())}</small>}
        {!!active.length && <small>
          {finishedSteps} processing steps finished on current schedules · {running} running · {outstanding} {outstanding === 1 ? "segment" : "segments"} left
        </small>}
        {lastActivity && <small>Last segment processed {stamp(lastActivity)}</small>}

        </details>

        {offlineFolders > 0 && <p role="alert">Recording folder unavailable for {offlineFolders} cameras.
          Reconnect the share and check worker access under Connected folders.</p>}
        {active.some(row => row.state === "failed") && <p role="alert">
          Indexing needs attention. <button type="button" onClick={event => {
            const details = event.currentTarget.closest("section")?.querySelector("details.index-schedules");
            if (details instanceof HTMLDetailsElement) {
              details.open = true;
              details.querySelector('[role="alert"]')?.scrollIntoView({block: "center"});
            }
          }}>Review failed schedule</button>
        </p>}
        {running > 0 && (workspace?.paused || active.some(row => row.running > 0 &&
          coverage?.some(camera => camera.camera_id === row.camera_id && camera.paused))) &&
          <p role="status">Running jobs can finish. Paused cameras will wait before starting another job.</p>}
        {workspace?.paused && searchableSeconds > 0 && <p>Ready footage stays searchable while paused.</p>}
        {workspace?.registering && eligibleSeconds > 0 && <p role="status">More recordings are being registered. The total can grow.</p>}
        {gapSeconds > 0 && <small>{duration(gapSeconds)} of gaps between recordings, excluded from progress.</small>}

        {searchableSeconds > 0 && <a href={`/investigate?site=${site}`}>Search ready footage</a>}
      </div>
      {!!coverage?.length && <div className="ops-card index-cameras" aria-label="Camera indexing">
        <div className="ops-line camera-tools"><h3>Cameras</h3>
          <button type="button" aria-pressed={bulkMode}
            onClick={() => {setBulkMode(!bulkMode); setCameraSelection([]);}}>
            {bulkMode ? "Finish selection" : "Manage several cameras"}
          </button>
          <button type="button" onClick={()=>editCamera("")}>Names and locations</button>
        </div>
        <small>Switch off to pause indexing. You can still play recordings and search ready footage.</small>
        <div className="ops-line">
        <label>Show cameras <select value={cameraFilter} onChange={event => {
          setCameraFilter(event.target.value);
          setCameraPage(0);
        }}>
          {["All", "Active", "Paused", "Ready", "Remaining"].map(value =>
            <option key={value}>{value}</option>)}
        </select></label>
        <label>Find camera <input type="search" value={cameraQuery}
          onChange={event => {setCameraQuery(event.target.value);setCameraPage(0);}}/></label></div>
        {bulkMode && <div className="ops-line">
          <button type="button" disabled={!visibleCameras.length}
            onClick={() => setCameraSelection(old => [...new Set([...old, ...visibleCameras.map(camera => camera.camera_id)])])}>Select this page</button>
          <button type="button" disabled={!filtered.length}
            onClick={() => setCameraSelection(old => [...new Set([...old, ...filtered.map(camera => camera.camera_id)])])}>Select all matching</button>
          <button type="button" disabled={!selection.length} onClick={() => setCameraSelection([])}>Clear selection</button>
        </div>}
        {!!selection.length && <div className="ops-line">
          <span>{selection.length} selected</span>
          <button type="button" onClick={()=>assignLocations(selection)}>Assign location</button>
          {selection.some(id => !filtered.some(camera => camera.camera_id === id)) &&
            <small>Selection includes cameras outside the filter. Actions apply to everyone selected.</small>}
          <button type="button" disabled={!!action || selection.length > 500}
            onClick={() => changePause(true, selection)}>Pause selected</button>
          <button type="button" disabled={!!action || selection.length > 500}
            onClick={() => changePause(false, selection)}>Enable selected</button>
          {selection.length > 500 && <small>Select up to 500 cameras per update.</small>}
        </div>}
        {!visibleCameras.length && <p>No cameras match your search.</p>}
        {visibleCameras.map(camera => <div className={"index-camera" + (bulkMode ? " selecting" : "")} key={camera.camera_id}>
          {bulkMode && <input type="checkbox" aria-label={"Select for indexing " + cameraLabel(camera)}
            checked={selection.includes(camera.camera_id)}
            onChange={event => {
              const checked = event.target.checked;
              setCameraSelection(old => checked ? [...old,camera.camera_id] : old.filter(id => id !== camera.camera_id));
            }}/>}
          <div>
            <strong>{cameraLabel(camera)}</strong>
            <span className="ops-pill">{cameraStatus(camera)}</span>
            {camera.eligible_seconds > 0 && <>
              <small>{duration(camera.searchable_seconds)} ready of {duration(camera.eligible_seconds)}</small>
              <progress aria-label={cameraLabel(camera) + " searchable coverage"}
                value={camera.searchable_seconds} max={camera.eligible_seconds}/>
            </>}
            <details className="camera-timing">
              <summary>View times and settings</summary>
              <small>Total processing time across this camera's completed steps. Live work is shown above.</small>
              <StageTimes samples={workspace?.progress?.cameras?.[camera.camera_id]} />
            {camera.latest_searchable && <div className="indexReady">
              {searchInterval(camera) || <small>Latest searchable time {stamp(camera.latest_searchable)}</small>}
            </div>}
            <div className="ops-line">
              <button type="button" className="cameraEdit" onClick={()=>editCamera(camera.camera_id)}>Preview or edit camera</button>
              <a href={`/storage?site=${site}&camera=${camera.camera_id}#camera-index-reset`}>
              {camera.reset_held ? "Review rebuild" : "Preview index reset"}
            </a>
            </div>
            </details>
          </div>
          <label className="index-switch">
            <input type="checkbox" role="switch" aria-label={"Index " + cameraLabel(camera)}
              checked={!camera.paused && !camera.reset_held} disabled={!!action || !!pollError || camera.reset_held}
              onChange={event => changePause(!event.target.checked, [camera.camera_id])}/>
            Index this camera {camera.paused || camera.reset_held ? "(off)" : "(on)"}
          </label>
        </div>)}
        {pages > 1 && <div className="ops-line">
          <button type="button" disabled={page === 0} onClick={() => setCameraPage(page - 1)}>Previous page</button>
          <span>Page {page + 1} of {pages}</span>
          <button type="button" disabled={page + 1 === pages} onClick={() => setCameraPage(page + 1)}>Next page</button>
        </div>}
      </div>}
      {workspace && (
        <details className="ops-card" open={!workspace.workers.recent_workers || workspace.volume.paused}>
          <summary>Worker and disk status</summary>
        <div role="status">
          <dl className="worker-readings">
            <dt>Worker status</dt>
            <dd>{workspace.workers.recent_workers ? (
            <strong>
              {workspace.workers.recent_workers} indexing worker
              {workspace.workers.recent_workers === 1 ? "" : "s"} recently
              connected
            </strong>
          ) : (
            <strong>Waiting for an indexing worker</strong>
            )}</dd>
            <dt>Last contact</dt>
            <dd>{workspace.workers.last_seen ? stamp(workspace.workers.last_seen) : "No contact recorded"}</dd>
          </dl>
          {!workspace.workers.recent_workers && (
            <p>Start the local indexing worker on the server. Existing searchable footage remains available.</p>
          )}
          {workspace.volume.paused && (
            <p>
              New jobs are paused. The evidence volume has{" "}
              {storageSize(workspace.volume.free_bytes)} free. The reserve is{" "}
              {storageSize(workspace.volume.reserve_bytes)}.
            </p>
          )}
        </div></details>
      )}
      {error && <p role="alert">{error}</p>}
      {pollError && (
        <p role="status">Could not refresh indexing status. {pollError}</p>
      )}
      {message && <p role="status">{message}</p>}
      {cameras.length > 0 ? (
        <details className="ops-card schedule-editor"><summary>Advanced scheduling</summary><form onSubmit={review}>
          <h3>Choose an indexing range</h3>
          <fieldset disabled={!!action} className="ops-fields">
            <div className="ops-line">
              <label>
                Schedule type
                <select
                  value={mode}
                  onChange={(event) =>
                    update(() => setMode(event.target.value as typeof mode))
                  }
                >
                  <option value="fixed">Fixed archive range</option>
                  <option value="ongoing">
                    Continuous as recordings arrive
                  </option>
                </select>
              </label>
              <label>
                Start{" "}
                <input
                  type="datetime-local"
                  step="1"
                  required
                  value={start}
                  onChange={(event) =>
                    update(() => setStart(event.target.value))
                  }
                />
              </label>
              {mode === "fixed" && (
                <label>
                  End{" "}
                  <input
                    type="datetime-local"
                    step="1"
                    required
                    value={end}
                    onChange={(event) =>
                      update(() => setEnd(event.target.value))
                    }
                  />
                </label>
              )}
              <p>Site time · {zone}</p>
            </div>
            <details open>
              <summary>
                {selected.length} of {cameras.length} mapped cameras selected
              </summary>
              <div className="ops-line">
                <button
                  type="button"
                  onClick={() =>
                    update(() =>
                      setSelected(cameras.map((camera) => camera.id)),
                    )
                  }
                >
                  Select all cameras
                </button>
                <button
                  type="button"
                  onClick={() => update(() => setSelected([]))}
                >
                  Clear selection
                </button>
              </div>
              <div className="ops-cameras">
                {cameras.map((camera) => (
                  <label key={camera.id}>
                    <input
                      type="checkbox"
                      checked={selected.includes(camera.id)}
                      onChange={(event) =>
                        update(() => {
                          const checked = event.target.checked;
                          setSelected((previous) =>
                            checked
                              ? [...previous, camera.id]
                              : previous.filter((id) => id !== camera.id),
                          );
                        })
                      }
                    />
                    {camera.name}
                  </label>
                ))}
              </div>
            </details>
            <button className="ops-primary" disabled={!selected.length}>
              Review indexing
            </button>
          </fieldset>
        </form></details>
      ) : null}
      {preview && (
        <section className="ops-card" aria-label="Indexing review">
          <h3>Review indexing</h3>
          {preview.ongoing && (
            <p>
              Preview covers the archive through {stamp(preview.review_end)}.
              The schedule also picks up newly finalized files.
            </p>
          )}
          <div className="ops-line">
            <span>{preview.jobs.cached} jobs reusable</span>
            <span>{preview.jobs.shared} already waiting or running</span>
            <span>{preview.jobs.to_queue} new jobs</span>
            {preview.jobs.to_queue > 0 && (
              <span>
                About {minutes(preview.estimate.new_work_seconds)} of new work
                on one worker
                {preview.estimate.baseline_stages.length > 0 &&
                  " using reference timings"}
              </span>
            )}
          </div>
          <div className="ops-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Camera</th>
                  <th>Recording available</th>
                  <th>Searchable now</th>
                  <th>Coverage details</th>
                </tr>
              </thead>
              <tbody>
                {preview.coverage.map((row) => (
                  <tr key={row.camera_id}>
                    <th scope="row">{name(row.camera_id)}</th>
                    <td>{minutes(row.registered_seconds)}</td>
                    <td>{minutes(row.covered_seconds)}</td>
                    <td>
                      {row.index_gaps.length ? (
                        <details>
                          <summary>View gaps</summary>
                          <ul>
                            {row.index_gaps.map((gap, index) => (
                              <li key={index}>
                                {stamp(gap.starts_at)} to {stamp(gap.ends_at)} ·{" "}
                                {gapLabels[gap.reason] ?? gap.reason}
                              </li>
                            ))}
                          </ul>
                        </details>
                      ) : (
                        "Fully indexed"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {preview.issues.map((issue) => (
            <p role="alert" key={issue.camera_id}>
              {name(issue.camera_id)}. {issue.message}
            </p>
          ))}
          <button
            type="button"
            className="ops-primary"
            disabled={!!action || !preview.can_start}
            onClick={schedule}
          >
            Start background indexing
          </button>
        </section>
      )}
      <details className="ops-card index-schedules"><summary>Schedule details</summary>
      {active.length ? (
        active.map(scheduleRow)
      ) : (
        <p>No active schedules for this site.</p>
      )}
      {completed.length > 0 && (
        <details>
          <summary>{completed.length} completed schedules</summary>
          {completed.map(scheduleRow)}
        </details>
      )}
      </details>
      <a href={`/investigate?site=${site}`}>Search indexed footage</a>
    </section>
  );
}
