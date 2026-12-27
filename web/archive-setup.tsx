import { useEffect, useState, type FormEvent } from "react";

type Location = { id: string; name: string };
type Mapping = { folder: string; name: string; location_id: string | null; sample: string; camera_id: string | null; saved: boolean };
type Recording = {
  folder: string | null;
  relative_path: string;
  starts_at: string | null;
  issue: string | null;
  observed_bytes: number;
  observed_modified_ns: string;
  registered: boolean;
  needs_review: boolean;
};
type Scan = {
  root: string;
  cameras: Mapping[];
  files: Recording[];
  next_path: string | null;
  issues: {path:string;reason:string}[];
  timezone: string;
};
type Preview = { jpeg_base64: string; duration_us: number | null };

type Job = { id: string; source_id: string; item_count: number; done: number; waiting_reason: string | null; failures: Record<string,string> };
type SourceState = {
  source_id: string; root: string; filename_time_format: string; enabled: boolean;
  sample: string | null; probe_pending: boolean;
  probe_result: { readable?: boolean; timed_out?: boolean } | null;
  summary: { state?: string; checked?: number; imported?: number; waiting?: number;
    awaiting_review?: number; message?: string; checked_at?: string;
    issues?: { path: string; reason: string }[] } | null;
};

type Reconciliation = { checked_count: number; missing: {relative_path:string}[];
  changed: {relative_path:string}[]; needs_review: {relative_path:string}[];
  next_cursor: string | null };

async function request<T>(path: string, body?: object, method = body ? "POST" : "GET"): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Check the archive setup fields.");
  }
  return data;
}

export function ArchiveSetup({ site, locations, cameras, refresh }: {
  site: string;
  locations: Location[];
  cameras: Location[];
  refresh: () => Promise<void>;
}) {
  const [root, setRoot] = useState("");
  const [format, setFormat] = useState("auto");
  const [scan, setScan] = useState<Scan>();
  const [mappings, setMappings] = useState<Mapping[]>([]);
  const [times, setTimes] = useState<Record<string, string>>({});
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [completed, setCompleted] = useState<Set<string>>(new Set());
  const [failures, setFailures] = useState<Record<string, string>>({});
  const [preview, setPreview] = useState<{ path: string; frame: Preview }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [sources, setSources] = useState<SourceState[]>([]);
  const [queued, setQueued] = useState<{id: string; paths: string[]}>();
  const [checks, setChecks] = useState<Record<string,Reconciliation>>({});
  const [loadingSource, setLoadingSource] = useState<string>();
  const [refreshKey, setRefreshKey] = useState(0);
  const path = "/v2/sites/" + site;
  const setup = path + "/archive-setup";

  useEffect(() => {
    let active = true;
    let timer: number;
    async function poll() {
      try {
        const [nextJobs, nextSources] = await Promise.all([
          request<Job[]>(setup + "/imports"),
          request<SourceState[]>(setup + "/discovery"),
        ]);
        if (active) {
          setJobs(nextJobs);
          setSources(nextSources);
        }
      } catch (error) {
        if (active) setError(String(error));
      } finally {
        if (active) timer = window.setTimeout(poll, 2500);
      }
    }
    void poll();
    return () => { active = false; window.clearTimeout(timer); };
  }, [setup, refreshKey]);

  const currentJob = jobs.find(job => job.id === queued?.id);
  useEffect(() => {
    if (queued && currentJob && currentJob.done === currentJob.item_count) {
      setCompleted(previous => new Set([...previous, ...queued.paths.filter(name => !currentJob.failures[name])]));
      setFailures(currentJob.failures);
      setQueued(undefined);
      void refresh().catch(error => setError(String(error)));
    }
  }, [queued, currentJob, refresh]);

  async function inspect(after?: string, source?: SourceState) {
    setBusy(true);
    setScan(undefined);
    setPreview(undefined);
    setError("");
    try {
      const result = await request<Scan>(setup + "/scan", {
        root: source?.root ?? root,
        filename_time_format: source?.filename_time_format ?? format,
        after: after ?? null,
      });
      setScan(result);
      setMappings(result.cameras);
      setTimes({});
      setFailures({});
      setCompleted(new Set());
      setSelected(new Set(result.files.filter(file =>
        file.folder && file.starts_at && !file.registered && !file.needs_review
      ).map(file => file.relative_path)));
    } catch (error) {
      setError(String(error));
    } finally {
      setBusy(false);
    }
  }

  async function sourceAction(source: SourceState, action: "toggle" | "probe" | "check") {
    setLoadingSource(source.source_id);
    setError("");
    try {
      const endpoint = setup + "/discovery/" + source.source_id;
      if (action === "toggle") {
        await request(endpoint, { enabled: !source.enabled }, "PUT");
      } else if (action === "probe") {
        await request(endpoint + "/probe", { path: source.sample });
      } else {
        const previous = checks[source.source_id];
        const result = await request<Reconciliation>(
          path + "/sources/" + source.source_id + "/discovery/reconcile",
          { limit: 100, after_path: previous?.next_cursor ?? null },
        );
        setChecks(old => ({ ...old, [source.source_id]: result }));
      }
      setRefreshKey(key => key + 1);
    } catch (error) {
      setError(String(error));
    } finally {
      setLoadingSource(undefined);
    }
  }

  async function showFrame(relative_path: string) {
    if (!scan) return;
    setBusy(true);
    setError("");
    setPreview(undefined);
    try {
      const frame = await request<Preview>(setup + "/preview", { root: scan.root, relative_path });
      setPreview({ path: relative_path, frame });
    } catch (error) {
      setError(String(error));
    } finally {
      setBusy(false);
    }
  }

  const pending = scan?.files.filter(file => file.folder && selected.has(file.relative_path) &&
    !file.registered && !completed.has(file.relative_path)) ?? [];

  async function register(event: FormEvent) {
    event.preventDefault();
    if (!scan || !pending.length) return;
    setError("");
    setBusy(true);
    try {
      const folders = new Set(pending.map(file => file.folder));
      const job = await request<Job>(setup + "/imports", {
        root: scan.root,
        filename_time_format: format,
        mappings: mappings.filter(item => folders.has(item.folder)).map(
          ({ folder, name, location_id, camera_id }) => ({ folder, name, location_id, camera_id })
        ),
        files: pending.map(file => ({
          channel: file.folder, relative_path: file.relative_path,
          observed_bytes: file.observed_bytes, observed_modified_ns: file.observed_modified_ns,
          starts_at: times[file.relative_path]?.trim() || file.starts_at,
        })),
      });
      setQueued({ id: job.id, paths: pending.map(file => file.relative_path) });
      setJobs(previous => [job, ...previous.filter(item => item.id !== job.id)]);
      setRefreshKey(key => key + 1);
    } catch (error) {
      setError(String(error));
    } finally {
      setBusy(false);
    }
  }

  function updateMapping(folder: string, changes: Partial<Mapping>) {
    setMappings(previous => previous.map(item => item.folder === folder ? { ...item, ...changes } : item));
  }

  return <section className="guidedArchive">
    <h2 id="archive-folder">Connect an archive folder</h2>
    <p>Use the server path for a mounted folder. Use camera folders with dated folders above or below them. The scan reads filenames and leaves your video in place.</p>
    <form onSubmit={event => { event.preventDefault(); void inspect(); }}>
      <label>Archive root
        <input required disabled={busy} value={root} placeholder="/archive/recordings" onChange={event => {
          setRoot(event.target.value);
          setScan(undefined);
        }}/>
      </label>
      <label>Filename time format
        <input required disabled={busy} value={format} onChange={event => {
          setFormat(event.target.value);
          setScan(undefined);
        }}/>
      </label>
      <small>Auto detects common names such as 20261225_090000.mp4 or 090000.mp4 in a dated folder. Enter a format such as %Y%m%d_%H%M%S to apply the same rule to every file.</small>
      <button disabled={busy}>Scan folder</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {scan && <form onSubmit={register}>
      <h3>Review cameras and recording times</h3>
      <p>{scan.cameras.length} camera folders · {scan.files.length} videos · {scan.timezone}</p>
      {scan.next_path && <p>Review and register this page before moving to the next page.</p>}
      {scan.issues.map(issue => <p key={issue.path} role="alert">{issue.path} ? {issue.reason}</p>)}
      {!scan.files.length && <p>No supported videos found. Check that the folder is mounted and contains video files.</p>}
      <div className="guidedMappings">
        {mappings.map(item => <div className="topologyEdge" key={item.folder}>
          <strong>{item.folder}</strong>
          {!item.saved && <label>Camera mapping<select value={item.camera_id ?? ""} disabled={busy || !!queued}
            onChange={event => updateMapping(item.folder, { camera_id: event.target.value || null })}>
            <option value="">Create a camera</option>
            {cameras.map(camera => <option key={camera.id} value={camera.id}>{camera.name}</option>)}
          </select></label>}
          <label>Camera name<input required disabled={busy || item.saved || !!item.camera_id} maxLength={100} value={item.name}
            onChange={event => updateMapping(item.folder, { name: event.target.value })}/></label>
          <label>Location<select disabled={busy || item.saved || !!item.camera_id} value={item.location_id ?? ""} onChange={event =>
            updateMapping(item.folder, { location_id: event.target.value || null })}>
            <option value="">Unassigned</option>
            {locations.map(place => <option key={place.id} value={place.id}>{place.name}</option>)}
          </select></label>
          <button type="button" disabled={busy} onClick={() => void showFrame(item.sample)}>Preview first frame</button>
          {preview?.path === item.sample && <div className="candidatePreview">
            <img alt={"First frame from " + item.sample} src={"data:image/jpeg;base64," + preview.frame.jpeg_base64}/>
            {preview.frame.duration_us != null && <span>{(preview.frame.duration_us / 1e6).toFixed(1)} seconds</span>}
          </div>}
        </div>)}
      </div>
      {scan.files.length > 0 && <label className="guidedCheck"><input type="checkbox"
        checked={scan.files.filter(file => file.starts_at && file.folder && !file.registered &&
          !file.needs_review && !completed.has(file.relative_path)).every(file => selected.has(file.relative_path))
          && pending.length > 0}
        disabled={busy || !!queued}
        onChange={event => setSelected(new Set(event.target.checked ? scan.files.filter(file =>
          file.starts_at && file.folder && !file.registered && !file.needs_review && !completed.has(file.relative_path)
        ).map(file => file.relative_path) : []))}/> Select files with clear recording times</label>}
      {scan.files.length > 0 && <details open>
        <summary>Recording files</summary>
        <div className="guidedFiles">
          {scan.files.map(file => {
            const name = file.relative_path;
            const done = file.registered || completed.has(name);
            const ready = Boolean(file.folder && (file.starts_at || times[name]?.trim()));
            return <div className="topologyEdge" key={name}>
              <strong>{name}</strong>
              {done ? <span>Registered</span> : <>
                {file.starts_at && <time dateTime={file.starts_at}>{new Date(file.starts_at).toLocaleString(
                  undefined, { timeZone: scan.timezone }
                )} · {scan.timezone}</time>}
                {file.needs_review && <span role="alert">Previously registered file changed or needs clock review. Confirm before selecting it.</span>}
                {file.issue && <span>{file.issue}</span>}
                {file.folder && <label>Recording start override<input disabled={busy} value={times[name] ?? ""}
                  placeholder="2026-12-25T09:00:00+05:30"
                  onChange={event => {
                    setTimes(previous => ({ ...previous, [name]: event.target.value }));
                    if (!file.starts_at && !event.target.value.trim()) setSelected(previous => {
                      const next = new Set(previous); next.delete(name); return next;
                    });
                  }}/></label>}
                <label className="guidedCheck"><input type="checkbox" checked={selected.has(name)}
                  disabled={busy || !ready} onChange={event => setSelected(previous => {
                    const next = new Set(previous);
                    if (event.target.checked) next.add(name); else next.delete(name);
                    return next;
                  })}/> Include in registration</label>
                {failures[name] && <span role="alert">{failures[name]}</span>}
              </>}
            </div>;
          })}
        </div>
      </details>}
      <small>Existing camera names and locations are kept. Edit them in the camera list below.</small>
      <button disabled={busy || !!queued || !pending.length}>Register {pending.length} selected videos</button>
      {scan.next_path && <button type="button" disabled={busy || !!queued}
        onClick={() => void inspect(scan.next_path ?? undefined)}>Next page</button>}
      {completed.size > 0 && <a href={"/?site=" + site}>Play registered footage in Cameras</a>}
    </form>}
    {jobs.length > 0 && <section aria-label="Registration progress">
      <h3>Registration progress</h3>
      {jobs.map(job => {
        const failed = Object.entries(job.failures);
        return <details key={job.id} open={job.id === queued?.id || (jobs[0].id === job.id && failed.length > 0)}>
          <summary>{job.done - failed.length} registered ? {job.item_count - job.done} waiting ? {failed.length} need attention</summary>
          <progress value={job.done} max={job.item_count}/>
          {job.waiting_reason && <p role="status">{job.waiting_reason}</p>}
          {failed.map(([name, error]) => <p key={name}>{name} ? {error}</p>)}
        </details>;
      })}
    </section>}
    {sources.length > 0 && <section>
      <h3>Connected folders</h3>
      {sources.map(source => <div key={source.source_id} className="topologyEdge">
        <strong>{source.root}</strong>
        <label className="guidedCheck"><input type="checkbox" checked={source.enabled}
          disabled={loadingSource === source.source_id} onChange={() => void sourceAction(source, "toggle")}/>
          Automatically register new files using the saved camera and time rules
        </label>
        {source.summary?.state && <p role="status">{source.summary.message ??
          ((source.summary.checked ?? 0) + " checked ? " + (source.summary.imported ?? 0) +
           " added ? " + (source.summary.awaiting_review ?? 0) + " need review ? " +
           (source.summary.waiting ?? 0) + " still settling")}</p>}
        {source.summary?.checked_at && <small>Last checked {new Date(source.summary.checked_at).toLocaleString()}</small>}
        {source.summary?.issues?.map(issue => <p key={issue.path + issue.reason}>{issue.path} ? {issue.reason}</p>)}
        <button type="button" disabled={busy || !!queued} onClick={() => {
          setRoot(source.root);
          setFormat(source.filename_time_format);
          void inspect(undefined, source);
        }}>Rescan folder</button>
        <button type="button" disabled={loadingSource === source.source_id}
          onClick={() => void sourceAction(source, "check")}>
          {checks[source.source_id]?.next_cursor ? "Check next 100 registered files" : "Check registered files"}
        </button>
        {checks[source.source_id] && <div>
          <p>{checks[source.source_id].checked_count} checked ? {checks[source.source_id].missing.length} missing ? {checks[source.source_id].changed.length} changed ? {checks[source.source_id].needs_review.length} need review</p>
          {checks[source.source_id].missing.map(file => <p key={file.relative_path}>{file.relative_path} ? unavailable. Catalogue history kept.</p>)}
        </div>}
        <button type="button" disabled={!source.sample || source.probe_pending || loadingSource === source.source_id}
          onClick={() => void sourceAction(source, "probe")}>Check worker access</button>
        {source.probe_pending && <small>Waiting for the processing worker to check a registered file.</small>}
        {source.probe_result && <small>{source.probe_result.timed_out ? "The processing worker did not respond." :
          source.probe_result.readable ? "The worker can read the registered file." :
            "The worker could not read the same file. Check its archive mount."}</small>}
      </div>)}
    </section>}
    {(sources.length > 0 || completed.size > 0) && <nav className="registryBar" aria-label="Finish setup">
      <a href={"/topology?site=" + site}>Review camera map</a>
      <a href="#indexing">Prepare footage for search</a>
      <a href={"/storage?site=" + site}>Review storage and retention</a>
      <a href={"/?site=" + site}>Check playback in Cameras</a>
    </nav>}
  </section>;
}
