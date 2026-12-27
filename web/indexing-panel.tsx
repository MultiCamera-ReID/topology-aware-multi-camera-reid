import { useEffect, useRef, useState, type FormEvent } from "react";
import "./archive-operations.css";

type Camera = { id: string; name: string };
type Workspace = {
  archive: { starts_at: string | null; ends_at: string | null };
  workers: { recent_workers: number; last_seen: string | null };
  volume: { free_bytes: number | null; reserve_bytes: number; paused: boolean };
};
type Schedule = {
  id: string;
  camera: string;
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
): Promise<T> {
  const response = await fetch(url, {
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
const gapLabels: Record<string, string> = {
  unavailable: "No readable recording",
  unindexed: "Ready to index",
  pending: "Awaiting indexing",
  failed: "Indexing failed",
  expired: "Index expired",
};

export function IndexingPanel({
  site,
  zone,
  cameras,
}: {
  site: string;
  zone: string;
  cameras: Camera[];
}) {
  const url = `/v2/sites/${site}/indexing-schedules`;
  const [workspace, setWorkspace] = useState<Workspace>();
  const [rows, setRows] = useState<Schedule[]>([]);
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
  const [pollError, setPollError] = useState("");
  const [message, setMessage] = useState("");
  const [reload, setReload] = useState(0);
  const initialRangeLoaded = useRef(false);
  const name = (id: string) =>
    cameras.find((camera) => camera.id === id)?.name ?? "Camera";
  const stamp = (value: string) =>
    new Date(value).toLocaleString(undefined, { timeZone: zone });

  useEffect(() => {
    let mounted = true;
    let timer: number;
    async function refresh() {
      try {
        const [overview, schedules] = await Promise.all([
          operationsApi<Workspace>(url + "/workspace"),
          operationsApi<Schedule[]>(url),
        ]);
        if (!mounted) return;
        setWorkspace(overview);
        setRows(schedules);
        setPollError("");
        if (
          !initialRangeLoaded.current &&
          overview.archive.starts_at &&
          overview.archive.ends_at
        ) {
          initialRangeLoaded.current = true;
          const latest = Date.parse(overview.archive.ends_at);
          const begin = Math.max(
            Date.parse(overview.archive.starts_at),
            latest - 86400000,
          );
          setStart(
            (value) => value || local(new Date(begin).toISOString(), zone),
          );
          setEnd((value) => value || local(overview.archive.ends_at!, zone));
        }
      } catch (reason) {
        if (mounted) setPollError(String(reason));
      } finally {
        if (mounted) timer = window.setTimeout(refresh, 10000);
      }
    }
    void refresh();
    return () => {
      mounted = false;
      window.clearTimeout(timer);
    };
  }, [url, zone, reload]);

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
      setReload((value) => value + 1);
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
      setReload((value) => value + 1);
      setMessage(`${row.camera} schedule updated.`);
    });
  }

  const active = rows.filter((row) => row.state !== "completed");
  const completed = rows.filter((row) => row.state === "completed");
  const preview = ready?.preview;
  function scheduleRow(row: Schedule) {
    return (
      <article className="ops-card" key={row.id}>
        <div className="ops-line">
          <strong>{row.camera}</strong>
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
            {row.backlog} segments outstanding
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
        <div className="ops-line">
          {row.state === "active" && (
            <button
              type="button"
              disabled={!!action}
              onClick={() => control(row, "pause")}
            >
              Pause
            </button>
          )}
          {["failed", "paused"].includes(row.state) && (
            <button
              type="button"
              disabled={!!action}
              onClick={() => control(row, "resume")}
            >
              Resume
            </button>
          )}
          {row.state !== "completed" && (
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
  return (
    <section className="archive-ops" id="indexing">
      <div className="ops-line">
        <h2>Background indexing</h2>
        <a href={`/storage?site=${site}`}>Storage and retention</a>
      </div>
      <p>
        Index recordings to make them searchable. Search uses the parts already
        indexed. You can watch registered video while indexing runs.
      </p>
      {workspace && (
        <div className="ops-card" role="status">
          {workspace.workers.recent_workers ? (
            <strong>
              {workspace.workers.recent_workers} indexing worker
              {workspace.workers.recent_workers === 1 ? "" : "s"} recently
              connected
            </strong>
          ) : (
            <strong>Waiting for an indexing worker</strong>
          )}
          {!workspace.workers.recent_workers && (
            <p>Schedules wait until a local archive worker connects.</p>
          )}
          {workspace.workers.last_seen && (
            <small>Last contact {stamp(workspace.workers.last_seen)}</small>
          )}
          {workspace.volume.paused && (
            <p>
              New jobs are paused. The evidence volume has{" "}
              {storageSize(workspace.volume.free_bytes)} free. The reserve is{" "}
              {storageSize(workspace.volume.reserve_bytes)}.
            </p>
          )}
        </div>
      )}
      {error && <p role="alert">{error}</p>}
      {pollError && (
        <p role="status">Could not refresh indexing status. {pollError}</p>
      )}
      {message && <p role="status">{message}</p>}
      {cameras.length > 0 ? (
        <form onSubmit={review} className="ops-card">
          <h3>Prepare footage for search</h3>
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
        </form>
      ) : (
        <p>Connect and register a recording folder to schedule indexing.</p>
      )}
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
      <h3>Schedules</h3>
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
      <a href={`/investigate?site=${site}`}>Search indexed footage</a>
    </section>
  );
}
