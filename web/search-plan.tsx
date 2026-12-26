import { useEffect, useMemo, useState, type FormEvent } from "react";
import { ArrowLeft, Search, SlidersHorizontal } from "lucide-react";
import "./search-plan.css";

type Site = { id: string; name: string; timezone: string };
type Camera = { id: string; name: string; location_id: string | null };
type Location = { id: string; name: string; parent_id: string | null };
type Interpretation = {
  status: string;
  intent?: string;
  subject?: string | null;
  attributes?: { colors?: string[]; clothing?: string[] };
  location?: { id: string; name: string; relation: string; camera_ids: string[]; excluded: boolean }[];
  time_range?: { starts_at: string; ends_at: string; timezone: string; source: string } | null;
  camera_scope?: { included_camera_ids: string[]; excluded_camera_ids: string[]; basis: string };
  topology_aware?: boolean;
  clarifications?: string[];
  limitations?: string[];
  warnings?: string[];
  topology_revision?: number;
};
type Result = {
  status: string;
  interpretation: Interpretation;
  processing: null | { plan_id?: string; expires_at?: string; segment_count?: number; coverage?: { camera_id: string; covered_seconds: number; missing_seconds: number }[]; work_counts?: Record<string, number> };
  coverage?: { camera_id: string; covered_seconds: number; missing_seconds: number }[];
  unavailable_recordings?: unknown[];
  execution_available?: boolean;
  message?: string;
};
const api = async <T,>(path: string, method = "GET", body?: object): Promise<T> => {
  const response = await fetch(path, { method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Request failed (${response.status})`);
  return data as T;
};
const stamp = (value?: string) => value ? new Date(value).toLocaleString() : "Not resolved";
const localInput = (value?: string) => {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};

export function SearchPlan() {
  const [sites, setSites] = useState<Site[]>([]);
  const [siteId, setSiteId] = useState("");
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [locations, setLocations] = useState<Location[]>([]);
  const [prompt, setPrompt] = useState("");
  const [result, setResult] = useState<Result>();
  const [selected, setSelected] = useState<string[]>([]);
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const site = sites.find((item) => item.id === siteId);
  const cameraNames = useMemo(() => new Map(cameras.map((item) => [item.id, item.name])), [cameras]);

  useEffect(() => {
    api<Site[]>("/v2/sites").then((items) => {
      setSites(items);
      if (items.length) setSiteId(items[0].id);
    }).catch((reason) => setError(String(reason)));
  }, []);
  useEffect(() => {
    if (!siteId) return;
    Promise.all([api<{ cameras: Camera[]; locations: Location[] }>(`/v2/sites/${siteId}`), api<{ edges: unknown[]; revision: number }>(`/v2/sites/${siteId}/topology`)]).then(([registry]) => {
      setCameras(registry.cameras);
      setLocations(registry.locations);
    }).catch((reason) => setError(String(reason)));
  }, [siteId]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!siteId) return;
    setBusy(true); setError(""); setResult(undefined);
    try {
      const value = await api<Result>(`/v2/sites/${siteId}/search-plans`, "POST", { prompt });
      setResult(value);
      const scope = value.interpretation.camera_scope?.included_camera_ids ?? [];
      setSelected(scope);
      setStart(localInput(value.interpretation.time_range?.starts_at));
      setEnd(localInput(value.interpretation.time_range?.ends_at));
    } catch (reason) { setError(String(reason)); }
    finally { setBusy(false); }
  }
  async function revise() {
    if (!siteId || !result?.processing?.plan_id || !start || !end) return;
    setBusy(true); setError("");
    try {
      const value = await api<Result>(`/v2/sites/${siteId}/search-plans/${result.processing.plan_id}/scope`, "POST", {
        camera_ids: selected,
        starts_at: new Date(start).toISOString(),
        ends_at: new Date(end).toISOString(),
      });
      setResult(value);
      setStart(localInput(value.interpretation.time_range?.starts_at) || start);
      setEnd(localInput(value.interpretation.time_range?.ends_at) || end);
    } catch (reason) { setError(String(reason)); }
    finally { setBusy(false); }
  }

  return <main className="search-plan-page">
    <header className="search-plan-header"><a href="/"> <ArrowLeft size={17}/> Cameras</a><span>V2 · On demand</span></header>
    <section className="search-plan-intro"><div className="search-plan-icon"><Search/></div><div><p className="eyebrow">ARCHIVE INVESTIGATION</p><h1>Search camera archive</h1><p>Describe a person and a time. Scout translates it into a camera and archive scope for you to review.</p></div></section>
    <form className="prompt-form" onSubmit={submit}>
      <label htmlFor="site">Camera site</label>
      <select id="site" value={siteId} onChange={(event) => { setSiteId(event.target.value); setResult(undefined); }}>
        {!sites.length && <option value="">No camera sites configured</option>}
        {sites.map((item) => <option value={item.id} key={item.id}>{item.name} · {item.timezone}</option>)}
      </select>
      <label htmlFor="prompt">What are you looking for?</label>
      <textarea id="prompt" required maxLength={2000} value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder="A person in a red jacket near the east entrance yesterday between 9 AM and 11 AM" />
      <button className="plan-button" disabled={busy || !siteId}><Search size={17}/>{busy ? "Preparing review…" : "Plan this search"}</button>
      <small>Video stays in the configured archive. This step reads its catalogue and plans only the requested interval.</small>
    </form>
    {error && <p role="alert" className="search-error">{error}</p>}
    {result && <section className="plan-result" aria-live="polite">
      <div className="result-title"><div><p className="eyebrow">PROPOSED SEARCH</p><h2>{result.status.replaceAll("_", " ")}</h2></div><span className="status-pill">{result.interpretation.intent?.replaceAll("_", " ") ?? "needs clarification"}</span></div>
      {result.interpretation.clarifications?.map((item) => <p className="plan-note" key={item}>{item}</p>)}
      {result.interpretation.limitations?.map((item) => <p className="plan-note limitation" key={item}>{item}</p>)}
      {result.interpretation.warnings?.map((item) => <p className="plan-note warning" key={item}>{item}</p>)}
      {result.interpretation.status === "ready" && <>
        <div className="interpretation-grid">
          <article><span>Person attributes</span><strong>{[...(result.interpretation.attributes?.colors ?? []), ...(result.interpretation.attributes?.clothing ?? [])].join(", ") || "No appearance details specified"}</strong></article>
          <article><span>Recognized places</span><strong>{result.interpretation.location?.map((item) => `${item.relation} ${item.name}`).join(" · ") || "All registered camera locations"}</strong></article>
          <article><span>Topology</span><strong>{result.interpretation.topology_aware ? `Applied · revision ${result.interpretation.topology_revision}` : "No location constraint"}</strong></article>
          <article><span>Time · {result.interpretation.time_range?.timezone}</span><strong>{stamp(result.interpretation.time_range?.starts_at)} – {stamp(result.interpretation.time_range?.ends_at)}</strong></article>
        </div>
        {result.interpretation.camera_scope && result.interpretation.intent !== "coverage_query" && <div className="scope-editor"><div className="scope-heading"><h3>Review camera and time scope</h3><span>{selected.length} camera(s)</span></div>
          {result.processing && <p className="plan-scale">Plan estimate: {result.processing.segment_count ?? 0} archive segment(s). No worker starts until a later milestone adds execution.</p>}
          <div className="camera-checks">{cameras.map((camera) => <label key={camera.id}><input type="checkbox" checked={selected.includes(camera.id)} onChange={(event) => setSelected((current) => event.target.checked ? [...current, camera.id] : current.filter((id) => id !== camera.id))}/>{camera.name}<small>{locations.find((item) => item.id === camera.location_id)?.name ?? "No location"}</small></label>)}</div>
          <div className="time-edit"><label>Start<input type="datetime-local" value={start} onChange={(event) => setStart(event.target.value)}/></label><label>End<input type="datetime-local" value={end} onChange={(event) => setEnd(event.target.value)}/></label></div>
          <button className="revise-button" disabled={busy || !selected.length || !result.processing?.plan_id} onClick={revise}><SlidersHorizontal size={16}/>Save reviewed scope</button>
        </div>}
        <div className="coverage-summary"><h3>Archive coverage</h3>{(result.processing?.coverage ?? result.coverage ?? []).length ? (result.processing?.coverage ?? result.coverage ?? []).map((item) => <p key={item.camera_id}><strong>{cameraNames.get(item.camera_id) ?? item.camera_id}</strong><span>{Math.round(item.covered_seconds / 60)} min covered · {Math.round(item.missing_seconds / 60)} min missing</span></p>) : <p>No recording rows cover this proposed period. Confirm archive discovery and camera channel mapping in Camera registry.</p>}</div>
        {result.message && <p className="execution-note">{result.message} No video is uploaded and no indexing worker starts from this screen.</p>}
      </>}
      {result.status === "coverage_report" && <div className="coverage-summary"><h3>Registered archive coverage</h3><p>This checks catalogue records. It cannot confirm whether a physical camera was powered on.</p>{(result.coverage ?? []).length ? result.coverage?.map((item) => <p key={item.camera_id}><strong>{cameraNames.get(item.camera_id) ?? item.camera_id}</strong><span>{Math.round(item.covered_seconds / 60)} min covered · {Math.round(item.missing_seconds / 60)} min missing</span></p>) : <p>No camera coverage rows were found for this period.</p>}</div>}
    </section>}
    <footer className="search-plan-footer">M6 plans the request and reports known coverage. M7 adds search execution and person matches. <a href="/registry">Open camera registry</a></footer>
  </main>;
}
