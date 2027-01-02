import { formatSiteDateTime } from "./ui-format";
import { instant } from "./search-window";
import { useWorkspaceActive } from "./workspace-active";
import { useEffect, useState, type FormEvent } from "react";

type Location = { id: string; name: string };
type Mapping = { folder: string; name: string; location_id: string | null; sample: string; camera_id: string | null; saved: boolean };
type Recording = {
  missing_time: boolean;
  folder: string | null;
  relative_path: string;
  starts_at: string | null;
  issue: string | null;
  observed_bytes: number;
  observed_modified_ns: string;
  registered: boolean;
  needs_review: boolean;
  settling: boolean;
};
type Scan = {
  clockOffset: number;
  continued?: boolean;
  root: string;
  cameras: Mapping[];
  files: Recording[];
  next_path: string | null;
  issues: {path:string;reason:string}[];
  timezone: string;
};
type Preview = { jpeg_base64: string; duration_us: number | null };
type FolderPage = {
  path: string;
  parent: string | null;
  folders: { name: string; path: string }[];
  truncated: boolean;
};

type Job = {
  created_at: string; updated_at: string; elapsed_seconds: number; current_channel: string | null;
  id: string; source_id: string; item_count: number; done: number;
  waiting_reason: string | null; failures: Record<string,string>;
};
type SourceState = {
  accessible?:boolean; last_import?:string;
  source_id: string; root: string; filename_time_format: string; enabled: boolean;
  sample: string | null; probe_pending: boolean;
  probe_result: { readable?: boolean; timed_out?: boolean } | null;
  summary: { last_success?:string; state?: string; checked?: number; imported?: number; waiting?: number;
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
  if (response.ok && path.endsWith("/scan")) {
    const server = Date.parse(response.headers.get("Date") ?? "");
    data.clockOffset = Number.isFinite(server) ? server - performance.now() : Date.now() - performance.now();
  }
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Check the archive setup fields.");
  }
  return data;
}

export function ArchiveSetup({ site, zone, bindings, locations, cameras, refresh }: {
  zone: string;
  bindings: {source_id:string; camera_id:string; ends_at:string|null}[];
  site: string;
  locations: Location[];
  cameras: Location[];
  refresh: () => Promise<void>;
}) {
  const [root, setRoot] = useState("");
  const [mount, setMount] = useState<{root:string; display:string}>();
  const [format, setFormat] = useState("auto");
  const [scan, setScan] = useState<Scan>();
  const [mappings, setMappings] = useState<Mapping[]>([]);
  const [overrides, setOverrides] = useState<Record<string, string>>({});
  const [sharedStart, setSharedStart] = useState("");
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
  const [loaded,setLoaded] = useState(false);
  const [paste,setPaste] = useState(false);
  const [lastScan,recordScan] = useState<Record<string,string>>({});
  const [notice,setNotice] = useState("");
  const [showConnection, setShowConnection] = useState(false);
  const [folderPage, setFolderPage] = useState<FolderPage>();
  const [browsing, setBrowsing] = useState(false);
  const [folderError, setFolderError] = useState("");
  const path = "/v2/sites/" + site;
  const workspaceActive = useWorkspaceActive();
  const setup = path + "/archive-setup";
  const chosen = root.trim() || (!paste ? mount?.root : "") || "";
  function displayPath(value: string) {
    if (!mount || !mount.display || value === "") return value;
    if (value === mount.root) return mount.display;
    const prefix = mount.root.replace(/\/$/, "") + "/";
    if (!value.startsWith(prefix)) return value;
    const separator = mount.display.includes("\\") ? "\\" : "/";
    return mount.display.replace(/[\\/]$/, "") + separator +
      value.slice(prefix.length).split("/").join(separator);
  }
  useEffect(() => {
    if (!workspaceActive) return;
    let active = true;
    request<{root:string; display:string}>(setup + "/mount").then(info => {
      if (active) setMount(info);
    }).catch(() => {
      if (active) setFolderError("Could not load the configured folder. Browse or paste a path.");
    });
    return () => { active = false; };
  }, [setup, workspaceActive]);

  function choosePath(value: string) {
    setRoot(value);
    setScan(undefined);
    setPreview(undefined);
    setError("");
  }

  async function browse(folder?: string) {
    setBrowsing(true);
    setFolderError("");
    try {
      setFolderPage(await request<FolderPage>(
        setup + "/folders" + (folder ? "?" + new URLSearchParams({ path: folder }) : "")
      ));
    } catch (reason) {
      setFolderError(String(reason));
    } finally {
      setBrowsing(false);
    }
  }

  useEffect(() => {
    if (!workspaceActive) return;
    let active = true;
    let timer: number;
    let accessAt = 0;
    async function poll() {
      try {
        const check = Date.now() >= accessAt;
        const [nextJobs, nextSources] = await Promise.all([
          request<Job[]>(setup + "/imports"),
          request<SourceState[]>(setup + "/discovery" + (check?"?check_access=true":"")),
        ]);
        if (active) {
          setLoaded(true);
          setJobs(nextJobs);
          if(check)accessAt=Date.now()+30000;
          setSources(previous=>check?nextSources:nextSources.map(source=>({
            ...source, accessible:previous.find(old=>old.source_id===source.source_id)?.accessible
          })));
        }
      } catch (error) {
        if (active) setError(String(error));
      } finally {
        if (active) timer = window.setTimeout(poll, 2500);
      }
    }
    void poll();
    return () => { active = false; window.clearTimeout(timer); };
  }, [setup, refreshKey, workspaceActive]);

  const currentJob = jobs.find(job => job.id === queued?.id);
  useEffect(() => {
    if (queued && currentJob && currentJob.done === currentJob.item_count) {
      setCompleted(previous => new Set([...previous, ...queued.paths.filter(name => !currentJob.failures[name])]));
      setFailures(currentJob.failures);
      setQueued(undefined);
      const count=currentJob.done-Object.keys(currentJob.failures).length;
      if (count) setNotice(count+" recording"+(count===1?"":"s")+" connected.");
      if (!Object.keys(currentJob.failures).length && !needsReview && !scan?.next_path) closeConnection();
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
        root: source?.root ?? chosen,
        filename_time_format: source?.filename_time_format ?? (format.trim() || "auto"),
        after: after ?? null,
      });
      if(source)setRefreshKey(key=>key+1);
      recordScan(old=>({...old,[result.root]:new Date().toISOString()}));
      setScan({...result, continued: !!after});
      setMappings(result.cameras);
      setOverrides({});
      setSharedStart("");
      setFailures({});
      setCompleted(new Set());
      setSelected(new Set(result.files.filter(file =>
        file.folder && file.starts_at && !file.registered && !file.needs_review && !file.settling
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

  // A shared clock only makes sense for a single clip per camera in a complete scan.
  const cameraKeys = new Map(mappings.map(m => [m.folder, m.camera_id || m.folder]));
  const cameraKey = (folder: string) => cameraKeys.get(folder) ?? folder;
  const counts = new Map<string, number>();
  for (const file of scan?.files ?? []) {
    if (!file.folder) continue;
    const key = cameraKey(file.folder);
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  const group = scan?.files.filter(file => !scan.next_path && !scan.continued && !scan.issues.length && !file.registered &&
    !file.needs_review && !file.settling &&
    file.folder && counts.get(cameraKey(file.folder)) === 1 && !file.starts_at &&
    file.missing_time) ?? [];
  const shared = group.length > 1 ? group.filter(file => !completed.has(file.relative_path)) : [];
  const times: Record<string, string> = {...overrides};
  for (const file of shared) {
    if (sharedStart && !times[file.relative_path]) times[file.relative_path] = sharedStart;
  }
  function changeSharedStart(value: string) {
    setSharedStart(value);
    setSelected(previous => {
      const next = new Set(previous);
      for (const {relative_path: name} of shared) {
        if (overrides[name]) continue;
        if (!value) next.delete(name);
        else if (!sharedStart) next.add(name);
      }
      return next;
    });
  }
  const confirmedFiles = scan?.files.filter(file => (file.starts_at || times[file.relative_path]) && file.folder && !file.registered &&
    !file.needs_review && !file.settling && !completed.has(file.relative_path)) ?? [];
  const pending = scan?.files.filter(file => file.folder && !file.settling && (file.starts_at || times[file.relative_path]) && selected.has(file.relative_path) &&
    !file.registered && !completed.has(file.relative_path)) ?? [];
  const needsReview = scan?.files.filter(file =>
    !file.registered && !completed.has(file.relative_path) &&
    (file.settling || !file.folder || !(file.starts_at || times[file.relative_path]?.trim()) ||
      (file.needs_review && !selected.has(file.relative_path)))
  ).length ?? 0;

  const now = performance.now() + (scan?.clockOffset ?? 0);
  function startOf(file: Recording) {
    const time = times[file.relative_path];
    return time ? instant(time, scan!.timezone) : Date.parse(file.starts_at ?? "");
  }
  const future = pending.filter(file => startOf(file) >= now);
  const invalid = pending.filter(file => !Number.isFinite(startOf(file)));
  const onlyShared = sharedStart && pending.every(file => shared.includes(file) && !overrides[file.relative_path]);
  const starts = [...new Set(pending.map(startOf).filter(Number.isFinite))].sort((a,b)=>a-b);
  async function register(event: FormEvent) {
    event.preventDefault();
    if (!scan || !pending.length || invalid.length || future.length) return;
    setError("");
    setBusy(true);
    try {
      const folders = new Set(pending.map(file => file.folder));
      const job = await request<Job>(setup + "/imports", {
        root: scan.root,
        filename_time_format: format.trim() || "auto",
        mappings: mappings.filter(item => folders.has(item.folder)).map(
          ({ folder, name, location_id, camera_id }) => ({ folder, name, location_id, camera_id })
        ),
        timezone: scan.timezone,
        local_times: Object.fromEntries(pending.filter(file=>times[file.relative_path])
          .map(file=>[file.relative_path,times[file.relative_path]])),
        files: pending.map(file => ({
          channel: file.folder, relative_path: file.relative_path,
          observed_bytes: file.observed_bytes, observed_modified_ns: file.observed_modified_ns,
          starts_at: times[file.relative_path] ? null : file.starts_at,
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

  function closeConnection() {
    setShowConnection(false);setPaste(false);setFolderPage(undefined);
    setFormat("auto");setFolderError("");choosePath("");
  }
  function rescan(source:SourceState){
    setShowConnection(true);setPaste(false);setFolderPage(undefined);
    setChecks(old=>{const next={...old};delete next[source.source_id];return next;});
    setRoot(source.root);setFormat(source.filename_time_format);setNotice("");
    void inspect(undefined,source);
  }
  const editing=loaded && (!sources.length || showConnection || !!scan || !!root);
  const dates=scan?.files.flatMap(f=>f.starts_at?[new Date(f.starts_at).toLocaleDateString("sv-SE",{timeZone:scan.timezone})]:[]).sort()??[];
  function outcome(job: Job) {
    const failed = Object.keys(job.failures).length;
    const count = job.done - failed;
    if (job.done < job.item_count) return "Registering recordings";
    if (!count) return "Registration failed";
    return failed ? "Partly registered" : "Registration complete";
  }
  const pendingJobs=jobs.filter(job=>job.done<job.item_count);
  return <section className="guidedArchive" id="archive-folder">
    {!loaded&&!error&&<p role="status">Checking folders...</p>}
    {loaded && <div className="folderHeading">
      <h2>{editing?"Connect an archive folder":"Recording folders"}</h2>
      {!!sources.length&&<button type="button" className="setupSecondary" disabled={busy||!!queued}
        onClick={()=>{if(editing)closeConnection();else {setShowConnection(true);setNotice("");}}}>
        {editing?"Close":"Add folder"}</button>}
    </div>}
    {!editing && sources.map(source=>{
      const count=new Set(bindings.filter(b=>b.source_id===source.source_id&&!b.ends_at).map(b=>b.camera_id)).size;
      const scanned=lastScan[source.root] || source.summary?.last_success || (source.summary?.state==="checked"?source.summary.checked_at:null);
      const last=[scanned,source.last_import,
        ...jobs.filter(j=>j.source_id===source.source_id).map(j=>j.created_at)]
        .filter((date):date is string=>!!date).sort((a,b)=>Date.parse(b)-Date.parse(a))[0];
      const unavailable=source.accessible===false || (source.accessible==null && source.summary?.state==="unreachable") || !!checks[source.source_id]?.missing.length;
      const worker=source.probe_result && !source.probe_result.readable;
      const latest=jobs.find(j=>j.source_id===source.source_id);
      const reasons = [...new Set(Object.values(latest?.failures ?? {}))];
      const review=source.summary?.awaiting_review || Object.keys(latest?.failures??{}).length;
      return <div className="folderRow" key={source.source_id}>
        <div><strong>{displayPath(source.root)}</strong>
          <small>{count} {count===1?"camera":"cameras"}
            {last && (last===scanned || !latest) && <> &middot; {last===scanned?"Last scan ":"Last import "}{formatSiteDateTime(last,zone)}</>}
          </small>
          {latest && <small>Latest attempt &middot; {outcome(latest)} &middot; {latest.done-Object.keys(latest.failures).length} of {latest.item_count} registered &middot; {formatSiteDateTime(latest.created_at,zone)}</small>}
          {latest && latest.done === latest.item_count && reasons.length > 0 &&
            <p role="alert">{Object.keys(latest.failures).length === 1 ? "One video" : Object.keys(latest.failures).length + " videos"} could not connect. {reasons[0]} Review the recordings and try again.</p>}
        </div>
        {unavailable ? <><span role="alert">Folder or files unavailable. Reconnect the drive.</span>
          <button type="button" disabled={busy||!!queued} onClick={()=>rescan(source)}>Retry</button></> :
          worker ? <><span role="alert">Worker access failed</span><button type="button" disabled={source.probe_pending||!source.sample} onClick={()=>void sourceAction(source,"probe")}>Retry</button></> :
          latest && latest.done < latest.item_count ? <span>Connecting</span> :
          review ? <button type="button" disabled={busy||!!queued} onClick={()=>rescan(source)}>Review {review} {review===1?"recording":"recordings"}</button> :
          <span className="folderBadge">Connected</span>}
      </div>
    })}
    {notice&&<small role="status">{notice}</small>}
    {editing && !queued &&
      <form aria-label="Recording folder" className="archiveFolderForm"
        onSubmit={event => { event.preventDefault(); if (chosen && !busy && !queued) void inspect(); }}>
        {!paste && chosen && <div className="archiveSelectedRoot">
          <small>{chosen === mount?.root ? "Configured recording folder" : "Selected folder"}</small>
          <strong>{displayPath(chosen)}</strong>
        </div>}
        {!scan && <p className="folder-instruction">Scan to review cameras. Your recordings stay in place.</p>}
        <div className="setupActions">
          {!paste && !folderPage && chosen && <button disabled={busy || browsing || !!queued}>Scan folder</button>}
          <button type="button" className="setupSecondary" disabled={busy || browsing || !!queued}
            onClick={() => {if(paste) choosePath("");setPaste(false);folderPage ? setFolderPage(undefined) : void browse();}}>
            {folderPage ? "Close browser" : "Browse folder"}
          </button>
          {!paste&&<button type="button" className="setupSecondary" disabled={busy||!!queued}
            onClick={()=>{choosePath("");setPaste(true);setFolderPage(undefined);}}>Paste path</button>}
          {mount && (paste || root) && <button type="button" className="setupSecondary"
            disabled={busy||browsing||!!queued} onClick={()=>{
              choosePath("");setPaste(false);setFolderPage(undefined);setFolderError("");
            }}>Use configured folder</button>}
          {browsing && <span role="status">Loading folders...</span>}
        </div>
        {folderError && <p role="alert">{folderError}</p>}
        {folderPage && <div className="setupFolderBrowser" aria-label="Server folders" aria-busy={browsing}>
          <strong>{displayPath(folderPage.path)}</strong>
          <div className="setupActions">
            {folderPage.parent && <button type="button" className="setupSecondary" disabled={browsing}
              onClick={() => void browse(folderPage.parent!)}>Parent folder</button>}
            <button type="button" disabled={browsing || busy || !!queued}
              onClick={() => { choosePath(folderPage.path); setFolderPage(undefined); }}>Use this folder</button>
          </div>
          {!folderPage.folders.length && <small>No subfolders here.</small>}
          <ul>{folderPage.folders.map(folder => <li key={folder.path}>
            <button type="button" className="setupSecondary" disabled={browsing}
              onClick={() => void browse(folder.path)}>{folder.name}</button>
          </li>)}</ul>
          {folderPage.truncated && <small>Showing the first 250 folders. Paste a path to open a folder outside this list.</small>}
        </div>}
        {paste&&<label>Folder path on the PersonReId server
          <input required maxLength={500} disabled={busy || !!queued} value={root}
            placeholder={mount?.display || "Paste a recording folder path"} onChange={event => choosePath(event.target.value)}/>
        </label>}
        <div className="setupActions">
          {paste && chosen && <button disabled={busy || !!queued}>Scan folder</button>}
          {busy && !scan && <span role="status">Checking the archive folder…</span>}
        </div>
        {!scan && <details className="setupHelp">
          <summary>Where do I find this folder?</summary>
          <p>Select the folder containing the camera folders. To use a different drive, ask the installer to change the recording folder on the server first.</p>
          <p>If you only sign in to a recorder website, ask your installer for a readable recording share or export the recordings to a folder on the PersonReId server.</p>
        </details>}
        {chosen && <details className="setupHelp">
          <summary>Fix recording time detection</summary>
          <label>Filename time format
            <input maxLength={100} disabled={busy || !!queued} value={format} onChange={event => {
              setFormat(event.target.value);
              setScan(undefined);
            }}/>
          </label>
          <small>Auto detects common names like 20261225_090000.mp4. Enter a pattern such as %Y%m%d_%H%M%S if the times are wrong.</small>
        </details>}
      </form>}
    {error && <p role="alert">{error}</p>}
    {scan && <form onSubmit={register}>
      <h3>{scan.cameras.length} {scan.cameras.length===1?"camera":"cameras"} found</h3>
      <p>{scan.files.length} videos{dates.length > 0 && <> &middot; {dates[0]}{dates.at(-1)!==dates[0]?" to "+dates.at(-1):""}</>} ({scan.timezone})</p>
      <div className="archiveScanSummary" role="status">
        <span><strong>{pending.length}</strong> selected to connect</span>
        {!!needsReview && <span><strong>{needsReview}</strong> to review</span>}
        {scan.files.some(file => file.registered || completed.has(file.relative_path)) &&
          <span><strong>{scan.files.filter(file => file.registered || completed.has(file.relative_path)).length}</strong> already registered</span>}
      </div>
      {scan.next_path && <p>These counts cover this page. Review it before moving to the next page.</p>}
      {scan.issues.map(issue => <p key={issue.path} role="alert">{issue.path} &middot; {issue.reason}</p>)}
      {!scan.files.length && <p role="status">No supported videos found. Check the drive is connected and choose a folder containing camera folders with MP4, AVI, MKV, MOV, M4V or TS recordings.</p>}
      {!!scan.files.length && scan.files.every(file => file.registered) &&
        <p role="status">All videos on this page are already connected. No new indexing is needed.</p>}
      <details className="setupHelp"><summary>Camera names, locations and previews</summary>
      <div className="guidedMappings">
        {mappings.map(item => <div className="topologyEdge" key={item.folder}>
          <strong>{item.folder}</strong>
          <small>{item.saved ? "Uses the saved camera mapping" : "Folder detected in this scan"}</small>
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
          <button type="button" className="setupSecondary" disabled={busy} onClick={() => void showFrame(item.sample)}>Preview first frame</button>
          {preview?.path === item.sample && <div className="candidatePreview">
            <img alt={"First frame from " + item.sample} src={"data:image/jpeg;base64," + preview.frame.jpeg_base64}/>
            {preview.frame.duration_us != null && <span>{(preview.frame.duration_us / 1e6).toFixed(1)} seconds</span>}
          </div>}
        </div>)}
      </div></details>
      {shared.length > 0 && <section className="sharedRecordingTime">
        <h3>Did these {shared.length} cameras start together?</h3>
        <p>Enter one time to select these videos together. Other start times stay unchanged.</p>
        <small>{shared.map(file => mappings.find(m => m.folder === file.folder)?.name || file.folder).join(" · ")}</small>
        <label>Shared start time ({scan.timezone})
          <input type="datetime-local" step="1" disabled={busy || !!queued} value={sharedStart}
            onChange={event => changeSharedStart(event.target.value)}/>
        </label>
        {sharedStart && Number.isFinite(instant(sharedStart, scan.timezone)) &&
          <strong>Shared start &middot; {formatSiteDateTime(instant(sharedStart, scan.timezone), scan.timezone)}
            {instant(sharedStart, scan.timezone) >= now && " (future start)"}
          </strong>}
        {sharedStart ? <button type="button" className="setupSecondary" disabled={busy || !!queued}
          onClick={() => changeSharedStart("")}>Clear shared time</button> :
          <small>Different starts? Enter them individually below.</small>}
      </section>}
      {confirmedFiles.length > 0 && <label className="guidedCheck"><input type="checkbox"
        checked={confirmedFiles.every(file => selected.has(file.relative_path))}
        disabled={busy || !!queued}
        onChange={event => {
          const include = event.target.checked;
          setSelected(previous => {
            const next = new Set(previous);
            for (const file of confirmedFiles) {
              if (include) next.add(file.relative_path);
              else next.delete(file.relative_path);
            }
            return next;
          });
        }}/> Select all videos with confirmed times</label>}
      {scan.files.length > 0 && <details className="setupHelp" key={scan.files[0].relative_path} open={scan.files.some(file=>!file.registered&&!shared.includes(file)&&(!file.starts_at||!file.folder||file.needs_review||file.settling))}>
        <summary>{needsReview ? "Review recording details" : "Choose individual videos"}</summary>
        <p>Check each start time ({scan.timezone}). Uncheck any video you want to skip.</p>
        {scan.files.some(file => !file.folder) && <p>Move videos without a camera folder into the correct folder and scan again.</p>}
        <div className="guidedFiles">
          {[...scan.files].sort((a,b)=>Number(!!a.starts_at&&!a.needs_review&&!!a.folder)-Number(!!b.starts_at&&!b.needs_review&&!!b.folder)).map(file => {
            const name = file.relative_path;
            const done = file.registered || completed.has(name);
            const ready = Boolean(file.folder && !file.settling && (file.starts_at || times[name]?.trim()));
            return <div className="topologyEdge" key={name}>
              <strong>{name}</strong>
              {done ? <span>Registered</span> : <>
                {Number.isFinite(startOf(file)) && <time dateTime={new Date(startOf(file)).toISOString()}>
                  {formatSiteDateTime(startOf(file), scan.timezone)}{startOf(file) >= now && " (future start)"}
                </time>}
                {file.needs_review && <span role="alert">Previously registered file changed or needs clock review. Confirm before selecting it.</span>}
                {file.issue && !times[name] && <span>{file.issue}</span>}
                {sharedStart && shared.includes(file) && !overrides[name] && <span>Using shared start time</span>}
                {file.settling && <span>Recently modified. Wait for the recording to finish and scan again.</span>}
                {file.folder && <label>{file.starts_at ? "Change start time (optional)" : "When did this recording start?"}<input aria-label="Recording start override" type="datetime-local" step="1" disabled={busy||!!queued} value={times[name] ?? ""}

                  onChange={event => {
                    const value = event.target.value;
                    setOverrides(previous => ({ ...previous, [name]: value }));
                    if (!file.starts_at && !value && !(sharedStart && shared.includes(file))) setSelected(previous => {
                      const next = new Set(previous); next.delete(name); return next;
                    });
                  }}/></label>}
                <label className="guidedCheck"><input type="checkbox" checked={selected.has(name)}
                  disabled={busy || !!queued || !ready} onChange={event => setSelected(previous => {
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
      {!!pending.length && <small>Selected videos will be prepared for search using server processing and storage. Pauses and date limits still apply.</small>}
      {!!starts.length && !onlyShared && <p aria-live="polite">Selected recording {starts.length === 1 ? "start" : "starts"} ({scan.timezone}) &middot; <strong>
        {formatSiteDateTime(starts[0],scan.timezone)}
        {starts.length > 1 && <> to {formatSiteDateTime(starts[starts.length-1],scan.timezone)}</>}
      </strong></p>}
      {!!invalid.length && <p role="alert" className="plan-note warning">
        Choose a valid, unambiguous start for {invalid[0].relative_path} in {scan.timezone}.
      </p>}
      {!!future.length && <p role="alert" className="plan-note warning">
        {future.length === 1 ? "One selected video starts" : `${future.length} selected videos start`} in the future.
        {" "}Check the date, year and time in {scan.timezone} before connecting.
        {" "}Server time here is {formatSiteDateTime(now,scan.timezone)}.
        {" "}{future[0].relative_path} starts at {formatSiteDateTime(startOf(future[0]),scan.timezone)}.
      </p>}
      {!!Object.keys(failures).length && !queued && <p role="alert" className="plan-note warning">
        Last attempt failed for {Object.keys(failures).length} videos. {Object.values(failures)[0]}
        {" "}Correct the start time or review individual videos, then try again.
      </p>}
      <button disabled={busy || !!queued || !pending.length || !!invalid.length || !!future.length}>
          {queued ? "Connecting recordings…" : pending.length ? "Connect and start indexing" : "Select videos to connect"}
      </button>
      {scan.next_path && <button type="button" disabled={busy || !!queued}
        onClick={() => void inspect(scan.next_path ?? undefined)}>Next page</button>}
      {completed.size > 0 && <a href={"/?site=" + site}>Play registered footage in Cameras</a>}
    </form>}
    {pendingJobs.map(job=>{
      const failed = Object.keys(job.failures).length;
      const elapsed = Math.floor(job.elapsed_seconds);
      const channel = job.id === queued?.id && mappings.find(m=>m.folder===job.current_channel)?.name;
      return <div className="connectionProgress" key={job.id}>
        <strong>{displayPath(sources.find(source=>source.source_id===job.source_id)?.root ?? scan?.root ?? "Recording folder")} &middot; {formatSiteDateTime(job.created_at,zone)}</strong>
        <strong role="status">{job.done-failed} of {job.item_count} videos connected
          {failed > 0 && <> · {failed} need attention</>}</strong>
        <progress aria-label="Videos checked" value={job.done} max={job.item_count}/>
        <span>{job.waiting_reason || (job.current_channel
          ? "Checking recording " + (job.done+1) + " · " + (channel || job.current_channel)
          : "Waiting to check recordings")}</span>
        <small>{Number.isFinite(elapsed) && <>{Math.floor(elapsed/60)}m {elapsed%60}s elapsed · </>}
          {job.done ? "Last video checked" : "Started"} {new Date(job.updated_at || job.created_at).toLocaleTimeString(undefined,{timeZone:zone})} ({zone})</small>
        <small>You can leave Setup. Videos connect in the background and become searchable as indexing finishes.</small>
      </div>;
    })}
    {!!sources.length&&<details className="folderDetails">
      <summary>Folder details and history</summary>
    {jobs.length > 0 && <section aria-label="Registration progress">
      <h3>Registration progress</h3>
      {sources.map(source => {
        const [latest, ...previous] = jobs.filter(job=>job.source_id===source.source_id);
        if (!latest) return null;
        function attempt(job: Job) {
          const failed = Object.entries(job.failures);
          return <div key={job.id} className="registrationAttempt">
            <strong>{outcome(job)}</strong> &middot; <time dateTime={job.created_at}>{formatSiteDateTime(job.created_at,zone)}</time>
            <p>{job.done - failed.length} of {job.item_count} registered &middot; {job.item_count-job.done} waiting &middot; {failed.length} need attention
              {job.done===job.item_count && Number.isFinite(job.elapsed_seconds) && <> &middot; {Math.round(job.elapsed_seconds)}s elapsed</>}</p>
            {job.waiting_reason && <p>{job.waiting_reason}</p>}
            {failed.map(([name, error]) => <p key={name}>{name} &middot; {error}</p>)}
          </div>;
        }
        return <section key={source.source_id}>
          <h4>{displayPath(source.root)}</h4>
          <strong>Latest attempt</strong>
          {attempt(latest)}
          {!!previous.length && <details>
            <summary>Previous attempts ({previous.length})</summary>
            {previous.map(attempt)}
          </details>}
        </section>;
      })}
    </section>}
    {sources.length > 0 && <section>
      <h3>Connected folders</h3>
      {sources.map(source => <div key={source.source_id} className="topologyEdge">
        <strong>{displayPath(source.root)}</strong>
        <label className="guidedCheck"><input type="checkbox" checked={source.enabled}
          disabled={loadingSource === source.source_id} onChange={() => void sourceAction(source, "toggle")}/>
          Automatically register new files using the saved camera and time rules
        </label>
        {source.summary?.state && <p role="status">{source.summary.message ??
          ((source.summary.checked ?? 0) + " checked - " + (source.summary.imported ?? 0) +
           " added - " + (source.summary.awaiting_review ?? 0) + " need review - " +
           (source.summary.waiting ?? 0) + " still settling")}</p>}
        {source.summary?.checked_at && <small>Last checked {formatSiteDateTime(source.summary.checked_at, zone)}</small>}
        {source.summary?.issues?.map(issue => <p key={issue.path + issue.reason}>{issue.path} &middot; {issue.reason}</p>)}
        <div className="setupActions">
          <button type="button" className="setupSecondary" disabled={busy || !!queued} onClick={() => rescan(source)}>Rescan folder</button>
          <button type="button" className="setupSecondary" disabled={loadingSource === source.source_id}
            onClick={() => void sourceAction(source, "check")}>
            {checks[source.source_id]?.next_cursor ? "Check next 100 registered files" : "Check registered files"}
          </button>
          <button type="button" className="setupSecondary" disabled={!source.sample || source.probe_pending || loadingSource === source.source_id}
            onClick={() => void sourceAction(source, "probe")}>Check worker access</button>
        </div>
        {checks[source.source_id] && <div>
          <p>{checks[source.source_id].checked_count} checked · {checks[source.source_id].missing.length} missing · {checks[source.source_id].changed.length} changed · {checks[source.source_id].needs_review.length} need review</p>
          {checks[source.source_id].missing.map(file => <p key={file.relative_path}>{file.relative_path} &middot; unavailable. Catalogue history kept.</p>)}
        </div>}
        {source.probe_pending && <small>Waiting for the processing worker to check a registered file.</small>}
        {source.probe_result && <small>{source.probe_result.timed_out ? "The processing worker did not respond." :
          source.probe_result.readable ? "The worker can read the registered file." :
            "The worker could not read the same file. Check its archive mount."}</small>}
      </div>)}
    </section>}
    </details>}
  </section>;
}
