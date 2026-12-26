import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Aperture,
  CalendarDays,
  Grid2X2,
  History,
  Network,
  Search,
  Settings2,
  HardDrive,
  Play,
  X,
  RefreshCw,
} from "lucide-react";
import { Registry } from "./registry";
import { CameraWall, type Place } from "./camera-wall";
import { SearchPlan } from "./search-plan";
import "./archive.css";

type Entry = { id: string; name: string };
type Site = Entry & { timezone: string; has_archive: boolean };
type Segment = {
  starts_at: string;
  ends_at: string;
  stages: Record<string, string> | null;
};
type Clip = {
  id: string;
  camera: string;
  start: string;
  end: string;
  issue: string | null;
  native: boolean;
  segments: Segment[];
};
type Day = { day: string; start: string; end: string; recordings: Clip[] };
type Info = {
  cameras: (Entry & { location_id: string | null })[];
  locations: Place[];
  sources: { id: string; adapter: string }[];
};
const query = new URLSearchParams(location.search);
const route = location.pathname;
const links = [
  ["/", "Cameras", Grid2X2],
  ["/coverage", "Coverage", CalendarDays],
  ["/investigate", "Search", Search],
  ["/history", "History", History],
  ["/topology", "Camera map", Network],
  ["/registry", "Setup", Settings2],
  ["/storage", "Storage", HardDrive],
] as const;
export const archivePage =
  links.some(([path]) => route === path) &&
  !(route === "/" && query.has("run"));
const millis = (s: string) => Date.parse(s);
const clock = (s: string, zone: string) =>
  new Date(s).toLocaleTimeString("en-GB", { timeZone: zone });
const base = (site: string) => "/v2/sites/" + site;
async function read<T>(url: string, method = "GET", body?: object): Promise<T> {
  const response = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  const value = await response.json().catch(() => null);
  if (!response.ok || value === null)
    throw Error(
      typeof value?.detail === "string"
        ? value.detail
        : "Unable to load archive data. Check the service and try again.",
    );
  return value;
}
function Load<T>({
  url,
  children,
}: {
  url: string;
  children: (value: T) => ReactNode;
}) {
  const [data, set] = useState<{ url: string; value?: T; error?: string }>();
  const [retry, refresh] = useState(0);
  useEffect(() => {
    let live = true;
    read<T>(url)
      .then((value) => live && set({ url, value }))
      .catch((e) => live && set({ url, error: e.message }));
    return () => {
      live = false;
    };
  }, [url, retry]);
  if (!data || data.url !== url) return <p role="status">Loading…</p>;
  if (data.error)
    return (
      <p role="alert">
        {data.error}{" "}
        <button onClick={() => refresh(retry + 1)}>Try again</button>
      </p>
    );
  return children(data.value!);
}
export function Archive() {
  return (
    <Load<Site[]> url="/v2/sites">
      {(sites) => {
        const current =
          sites.find((s) => s.id === query.get("site")) ??
          sites.find((s) => s.id === localStorage.getItem("archive.site")) ??
          sites[0];
        const site = current?.id ?? "";
        const href = (path: string) => path + "?site=" + site;
        return (
          <div className="arc">
            <aside>
              <a className="arcLogo" href={href("/")}>
                <Aperture /> PersonReId
              </a>
              <nav>
                {links.map(([path, title, Icon]) => (
                  <a
                    key={path}
                    href={href(path)}
                    aria-current={route === path ? "page" : undefined}
                  >
                    <Icon />
                    {title}
                  </a>
                ))}
              </nav>
            </aside>
            <div className="desk">
              <div className="bar">
                <select
                  aria-label="Active site"
                  value={site}
                  onChange={(e) => {
                    localStorage.setItem("archive.site", e.target.value);
                    location.assign(route + "?site=" + e.target.value);
                  }}
                >
                  {!site && <option value="">No sites</option>}
                  {sites.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
                <span>{current?.timezone}</span>
                <button aria-label="Refresh" onClick={() => location.reload()}>
                  <RefreshCw />
                </button>
              </div>
              {route === "/registry" ? (
                <Registry initial={site} />
              ) : !current ? (
                <section className="sheet">
                  <h1>Connect your first archive</h1>
                  <a href="/registry">Set up a site and cameras →</a>
                </section>
              ) : route === "/investigate" ? (
                <SearchPlan
                  initial={site}
                  resume={query.get("request") || ""}
                />
              ) : (
                <section className="sheet">
                  {route === "/storage" ? (
                    <Storage site={site} />
                  ) : route === "/history" ? (
                    <Past site={current} />
                  ) : route === "/topology" ? (
                    <MapView site={site} />
                  ) : (
                    <Load<Info> url={base(site)}>
                      {(info) => <Cameras key={current.id} info={info} site={current} />}
                    </Load>
                  )}
                </section>
              )}
            </div>
          </div>
        );
      }}
    </Load>
  );
}

function state(segment: Segment) {
  const values = Object.values(segment.stages ?? {});
  if (values.some((x) => ["failed", "blocked"].includes(x))) return "Failed";
  if (values.includes("leased")) return "Processing";
  if (values.includes("pending")) return "Queued";
  if (values.includes("evicted")) return "Expired";
  if (values.length === 3 && values.every((x) => x === "complete"))
    return "Indexed";
  return values.length ? "Partial" : "Unprocessed";
}
const media = (site: string, id: string) =>
  base(site) + "/archive/" + id + "/playback";
export function Watch({
  site,
  id,
  start,
  end,
  at,
  label,
  zone,
}: {
  site: string;
  id: string;
  start: string;
  end: string;
  at: string;
  label: string;
  zone: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [offset, set] = useState(0);
  const [error, fail] = useState(false);
  const [open, show] = useState(false);
  const [eventTime, setEventTime] = useState(at);
  const point = Math.max(0, (millis(open ? eventTime : at) - millis(start)) / 1000);
  const duration = (millis(end) - millis(start)) / 1000;
  const [jump, move] = useState(0);
  const seek = (n: number) => {
    fail(false);
    move(Math.max(0, Math.floor(n)));
    set(Math.max(0, n));
  };
  return (
    <>
      <button
        className="watch"
        onClick={() => {
          setEventTime(at);
          seek(point - 5);
          show(true);
          ref.current?.showModal();
        }}
      >
        <Play /> Play footage
      </button>
      <dialog ref={ref} onClose={() => show(false)} className="viewer">
        <div className="line">
          <strong>
            {label} · {clock(eventTime, zone)} · {zone}
          </strong>
          <button
            aria-label="Close playback"
            onClick={() => ref.current?.close()}
          >
            <X />
          </button>
        </div>
        {open && !error && (
          <video
            controls
            autoPlay
            muted
            playsInline
            key={offset}
            src={media(site, id) + "?offset=" + offset}
            onError={() => fail(true)}
          />
        )}
        {error && (
          <p role="alert">
            No playable footage at this point. Check the recording bounds and
            source connection.
          </p>
        )}
        <div className="line">
          <button disabled={!offset} onClick={() => seek(offset - 15)}>
            ← Earlier
          </button>
          <button onClick={() => seek(point - 5)}>Return to event</button>
          <span>
            Clip starts{" "}
            {clock(new Date(millis(start) + offset * 1000).toISOString(), zone)}
          </span>
          <button disabled={offset + 15 >= duration} onClick={() => seek(offset + 15)}>Later →</button>
        </div>
        {duration > 15 && <div className="line">
          <input type="range" aria-label="Recording position" min={0}
            max={Math.max(0, Math.ceil(duration)-1)} value={jump}
            onChange={e=>move(Number(e.target.value))}/>
          <button onClick={()=>seek(jump)}>Jump to {clock(new Date(millis(start)+jump*1000).toISOString(),zone)}</button>
        </div>}
      </dialog>
    </>
  );
}

function Cameras({ site, info }: { site: Site; info: Info }) {
  const [date, set] = useState(query.get("day") || "");
  const [filter, search] = useState("");
  const [expanded, expand] = useState<string[]>([]);
  const [minute, choose] = useState("");
  const [locations, setLocations] = useState(info.locations);
  const [assignments, setAssignments] = useState<Record<string, string | null>>({});
  const toggle = (id: string) =>
    expand((old) =>
      old.includes(id) ? old.filter((x) => x !== id) : [...old, id],
    );
  const coverage = route === "/coverage";
  const cameras = info.cameras.filter((c) =>
    c.name.toLowerCase().includes(filter.trim().toLowerCase()),
  ).map(camera => ({
    ...camera, location_id: camera.id in assignments ? assignments[camera.id] : camera.location_id,
  }));
  return (
    <>
      <div className="line">
        <div>
          <small>RECORDED FOOTAGE</small>
          <h1>{coverage ? "Archive coverage" : "Cameras"}</h1>
        </div>
        <a className="action" href={"/investigate?site=" + site.id}>
          <Search /> Search archive
        </a>
      </div>
      <Load<Day>
        url={
          base(site.id) +
          "/archive" +
          (date ? "?day=" + encodeURIComponent(date) : "")
        }
      >
        {(data) => {
          const target = minute ? data.day + "T" + minute : null;
          const clips = data.recordings.filter((c) => {
            if (!target) return true;
            const local = (value: string) =>
              new Date(value).toLocaleDateString("sv-SE", {
                timeZone: site.timezone,
              }) +
              "T" +
              clock(value, site.timezone).slice(0, 5);
            return (
              local(c.start) <= target &&
              local(new Date(millis(c.end) - 1).toISOString()) >= target
            );
          });
          const available = new Set(
            clips.filter((c) => !c.issue).map((c) => c.camera),
          );
          return (
            <>
              <div className="line filters">
                <input
                  type="date"
                  aria-label="Archive day"
                  value={data.day}
                  onChange={(e) => set(e.target.value)}
                />
                <input
                  type="time"
                  aria-label={coverage ? "Filter by minute" : "Start playback at minute"}
                  title={coverage ? "Show recordings overlapping this minute" : "Start the shared clock at this minute"}
                  value={minute}
                  onChange={(e) => choose(e.target.value)}
                />
                <button
                  onClick={() => {
                    set("");
                    choose("");
                  }}
                >
                  Latest
                </button>
                <span>
                  {available.size} of {info.cameras.length} cameras with footage{minute && !coverage ? " in this minute" : ""}
                </span>
                <input
                  type="search"
                  placeholder="Filter cameras"
                  aria-label="Filter cameras"
                  value={filter}
                  onChange={(e) => search(e.target.value)}
                />
              </div>
              {!clips.length && (coverage || !data.recordings.length) && (
                <p className="notice">
                  No recordings catalogued for this selection.{" "}
                  <a href={"/registry?site=" + site.id}>
                    Check folders and scan recordings →
                  </a>
                </p>
              )}
              {!cameras.length && (
                <p>
                  {info.cameras.length
                    ? "No cameras match this filter."
                    : "Add cameras in Setup."}
                </p>
              )}
              {info.sources
                .filter((s) => s.adapter === "local-folder")
                .map((s, i) => (
                  <Load<{
                    root_available: boolean;
                    configured_channels: number;
                  }>
                    key={s.id}
                    url={
                      base(site.id) +
                      "/sources/" +
                      s.id +
                      "/discovery/capabilities"
                    }
                  >
                    {(value) => (
                      <p>
                        Source {i + 1} /{" "}
                        {value.root_available
                          ? value.configured_channels +
                            " channel folders connected"
                          : "Check the root folder or channel mapping"}{" "}
                        <a href={"/registry?site=" + site.id}>Manage</a>
                      </p>
                    )}
                  </Load>
                ))}
              {coverage && (
                <p>
                  Open a camera to see exact intervals and processing stages.
                  Grey areas have no catalogued footage.
                </p>
              )}
              {coverage ? <div className="timeline">
                {cameras.map((c) => {
                  const list = clips.filter((x) => x.camera === c.id);
                  const intervals = expanded.includes(c.id)
                    ? list.map((x) => (
                        <div key={x.id} className="interval">
                          <b>
                            {clock(x.start, site.timezone)} –{" "}
                            {clock(x.end, site.timezone)}
                          </b>
                          {x.issue ? (
                            <p>{x.issue}</p>
                          ) : (
                            <Watch
                              site={site.id}
                              id={x.id}
                              start={x.start}
                              end={x.end}
                              at={x.start}
                              zone={site.timezone}
                              label={c.name}
                            />
                          )}
                          {x.segments.map((seg) => (
                            <p key={seg.starts_at}>
                              {clock(seg.starts_at, site.timezone)} –{" "}
                              {clock(seg.ends_at, site.timezone)} · {state(seg)}
                              <br />
                              {Object.entries(seg.stages ?? {})
                                .map(([k, v]) => k + " " + v)
                                .join(" · ")}
                            </p>
                          ))}
                        </div>
                      ))
                    : [];
                  return (
                      <details
                        key={c.id}
                        className="panel"
                        onToggle={(e) => {
                          if (e.currentTarget.open !== expanded.includes(c.id))
                            toggle(c.id);
                        }}
                      >
                        <summary>
                          {c.name} · {list.length} recordings
                          <div className="rail">
                            {list.map((x) => {
                              const pos = (t: string) =>
                                Math.min(
                                  100,
                                  Math.max(
                                    0,
                                    ((millis(t) - millis(data.start)) /
                                      (millis(data.end) - millis(data.start))) *
                                      100,
                                  ),
                                );
                              return (
                                <i
                                  key={x.id}
                                  style={{
                                    left: pos(x.start) + "%",
                                    width: pos(x.end) - pos(x.start) + "%",
                                    background: x.issue ? "#c45734" : "#128477",
                                  }}
                                />
                              );
                            })}
                          </div>
                          <div className="line">
                            <span>00</span>
                            <span>06</span>
                            <span>12</span>
                            <span>18</span>
                            <span>24</span>
                          </div>
                        </summary>
                        {intervals.length
                          ? intervals
                          : "No footage for this day"}
                      </details>
                    );
                })}
              </div> : <CameraWall key={data.day + ":" + minute}
                site={site.id} zone={site.timezone} day={data} minute={minute}
                cameras={cameras} locations={locations}
                saveLocation={(camera, place, assignment) => {
                  if (place) setLocations(old => old.some(item => item.id === place.id)
                    ? old.map(item => item.id === place.id ? place : item)
                    : [...old, place]);
                  if (assignment !== undefined) setAssignments(old => ({ ...old, [camera]: assignment }));
                }}
                details={(camera, time) => {
                  const list = data.recordings.filter(item => item.camera === camera.id);
                  const current = list.find(item => !item.issue && millis(item.start) <= time && time < millis(item.end));
                  const sample = current || list.find(item => !item.issue);
                  return <>
                    {sample && <Watch site={site.id} id={sample.id} start={sample.start}
                      end={sample.end} at={current ? new Date(time).toISOString() : sample.start}
                      label={camera.name} zone={site.timezone}/>}
                    {list.length > 0 && <details>
                      <summary>{list.length} {list.length === 1 ? "recording" : "recordings"} · View intervals</summary>
                      {list.map(item => <div className="interval" key={item.id}>
                        <b>{clock(item.start, site.timezone)} – {clock(item.end, site.timezone)}</b>
                        {item.issue ? <p>{item.issue}</p> : <Watch site={site.id} id={item.id}
                          start={item.start} end={item.end} at={item.start} label={camera.name} zone={site.timezone}/>}
                        {item.segments.map(segment => <p key={segment.starts_at}>
                          {clock(segment.starts_at, site.timezone)} – {clock(segment.ends_at, site.timezone)}
                          {" · "}{state(segment)}
                        </p>)}
                      </div>)}
                    </details>}
                  </>;
                }}/>
              }
            </>
          );
        }}
      </Load>
    </>
  );
}

type Job = {
  id: string;
  prompt: string;
  start: string;
  end: string;
  state: string;
  total: number;
  done: number;
  failed: number;
  evicted: number;
  created_at: string;
};
function Past({ site }: { site: Site }) {
  const [offset, page] = useState(0);
  const when = (t: string) =>
    new Date(t).toLocaleString("en-GB", { timeZone: site.timezone });
  return (
    <>
      <h1>Search history</h1>
      <Load<Job[]> url={base(site.id) + "/investigations?offset=" + offset}>
        {(jobs) => (
          <>
            {!jobs.length && (
              <p>
                No more searches.{" "}
                <a href={"/investigate?site=" + site.id}>Start a search →</a>
              </p>
            )}
            {jobs.map((j) => (
              <article className="panel" key={j.id}>
                <div className="line">
                  <strong>{j.prompt}</strong>
                  <a
                    className="watch"
                    href={"/investigate?site=" + site.id + "&request=" + j.id}
                  >
                    Review →
                  </a>
                </div>
                <p>
                  {when(j.start)} – {when(j.end)}
                </p>
                <span>
                  Submitted {when(j.created_at)} ·{" "}
                  {["cancelled", "paused"].includes(j.state)
                    ? j.state
                    : j.evicted
                      ? "Expired"
                      : j.failed
                        ? "Issues"
                        : j.done === j.total
                          ? "Processing finished"
                          : "In progress"}{" "}
                  · {j.done}/{j.total} jobs complete
                </span>
              </article>
            ))}
            <div className="line">
              <button disabled={!offset} onClick={() => page(offset - 25)}>
                Previous
              </button>
              <button
                disabled={jobs.length < 25}
                onClick={() => page(offset + 25)}
              >
                Next
              </button>
            </div>
          </>
        )}
      </Load>
    </>
  );
}
type Graph = {
  revision: number;
  cameras: Entry[];
  edges: {
    source_camera_id: string;
    target_camera_id: string;
    relationship: string;
    travel_seconds?: number[];
  }[];
};
function MapView({ site }: { site: string }) {
  return (
    <>
      <div className="line">
        <h1>Camera map</h1>
        <a href={"/registry?site=" + site + "#routes"}>Edit connections →</a>
      </div>
      <Load<Graph> url={base(site) + "/topology"}>
        {(g) => {
          const name = (id: string) => g.cameras.find((c) => c.id === id)?.name;
          return (
            <>
              <p>
                Revision {g.revision} · {g.edges.length} connections · Travel
                times show fastest, typical and slowest journeys.
              </p>
              <div className="walls">
                {g.cameras.map((c) => {
                  const edges = g.edges.filter(
                    (e) =>
                      e.source_camera_id === c.id ||
                      e.target_camera_id === c.id,
                  );
                  return (
                    <article className="panel" key={c.id}>
                      <strong>{c.name}</strong>
                      {!edges.length && <p>No known connections</p>}
                      {edges.map((e, i) => (
                        <p key={i}>
                          {name(e.source_camera_id)}{" "}
                          {e.relationship === "overlap" ? "↔" : "→"}{" "}
                          {name(e.target_camera_id)}
                          <br />
                          <small>
                            {e.travel_seconds?.join(" / ")
                              ? e.travel_seconds.join(" / ") + " sec"
                              : "Overlapping views"}
                          </small>
                        </p>
                      ))}
                    </article>
                  );
                })}
              </div>
            </>
          );
        }}
      </Load>
    </>
  );
}
type Cache = {
  policy: {
    max_bytes: number;
    max_age_days: number;
    crop_retention_days: number;
  };
  usage: {
    vector_bytes: number;
    crop_bytes: number;
    total_bytes: number;
    crop_count: number;
  };
  capacity: { estimated_days_to_limit: number | null; remaining_bytes: number };
  pending_files: number;
  failed_files: number;
};
const unit = 1024 ** 2;
const size = (n: number) =>
  (n / unit).toLocaleString(undefined, { maximumFractionDigits: 2 }) + " MiB";
function Storage({ site }: { site: string }) {
  const url = base(site) + "/cache";
  const [message, say] = useState("");
  const [busy, lock] = useState(false);
  const [version, set] = useState(0);
  async function change(form?: FormData) {
    if (
      !form &&
      !confirm(
        "Remove eligible cached analysis and expired crops now? Old results may need to be rebuilt.",
      )
    )
      return;
    lock(true);
    try {
      if (form) {
        await read(url, "PUT", {
          max_bytes: Math.round(Number(form.get("budget")) * unit),
          max_age_days: Number(form.get("age")),
          crop_retention_days: Number(form.get("retention")),
        });
        say("Policy saved. Automatic maintenance runs every five minutes.");
      } else {
        const result = await read<{
          bytes_released: number;
          within_budget: boolean;
          crop_delete_errors: number;
        }>(url + "/cleanup", "POST");
        say(
          "Released " +
            size(result.bytes_released) +
            ". " +
            (result.within_budget ? "Within budget." : "Still above budget.") +
            " File errors " +
            result.crop_delete_errors,
        );
      }
      set(version + 1);
    } catch (e) {
      say(String(e));
    } finally {
      lock(false);
    }
  }
  return (
    <>
      <h1>Storage</h1>
      <p role="status">{message}</p>
      <Load<Cache> key={version} url={url}>
        {({
          policy: p,
          usage: u,
          capacity: c,
          pending_files,
          failed_files,
        }) => (
          <>
            <article className="panel">
              <h2>
                {size(u.total_bytes)} of {size(p.max_bytes)}
              </h2>
              <progress value={u.total_bytes} max={p.max_bytes} />
              <p>
                {size(u.vector_bytes)} vectors · {size(u.crop_bytes)} across{" "}
                {u.crop_count} files
              </p>
              <p>
                {u.total_bytes > p.max_bytes
                  ? "Above budget"
                  : size(c.remaining_bytes) + " remaining"}{" "}
                ·{" "}
                {c.estimated_days_to_limit == null
                  ? "Forecast needs at least one day of positive growth"
                  : c.estimated_days_to_limit + " estimated days remaining"}
              </p>
              <p>
                Pending file removals {pending_files} · Errors {failed_files}
              </p>
            </article>
            <form
              className="panel"
              onSubmit={(e) => {
                e.preventDefault();
                void change(new FormData(e.currentTarget));
              }}
            >
              <h2>Cache policy</h2>
              <p>
                The budget covers vectors and cached files. Original recordings
                stay at the source. Expired crops and analysis may become
                unavailable.
              </p>
              <div className="line filters">
                <label>
                  Budget in MiB
                  <input
                    required
                    type="number"
                    min="64"
                    max="1048576"
                    step="any"
                    name="budget"
                    defaultValue={p.max_bytes / unit}
                  />
                </label>
                <label>
                  Idle days before vector eviction under pressure
                  <input
                    required
                    type="number"
                    min="1"
                    max="365"
                    name="age"
                    defaultValue={p.max_age_days}
                  />
                </label>
                <label>
                  Idle days before crop and analysis expiry
                  <input
                    required
                    type="number"
                    min="1"
                    max="365"
                    name="retention"
                    defaultValue={p.crop_retention_days}
                  />
                </label>
              </div>
              <div className="line">
                <button className="action" disabled={busy}>
                  Save policy
                </button>
                <button type="button" disabled={busy} onClick={() => change()}>
                  Run saved cleanup policy
                </button>
              </div>
            </form>
          </>
        )}
      </Load>
    </>
  );
}
