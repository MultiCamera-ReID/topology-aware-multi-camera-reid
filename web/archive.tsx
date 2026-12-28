import { useEffect, useLayoutEffect, useRef, useState, type MouseEvent, type ReactNode } from "react";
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
import { Registry, SiteForm } from "./registry";
import { indexState, missingIntervals, type Segment } from "./archive-coverage";
import { CameraWall, type Place } from "./camera-wall";
import { inputLabel } from "./photo-picker";
import { SearchPlan } from "./search-plan";
import { StoragePanel } from "./storage-panel";
import { TopologyMap } from "./topology-map";
import { WorkspaceActive, useWorkspaceActive } from "./workspace-active";
import "./archive.css";

type Entry = { id: string; name: string };
type Site = Entry & { timezone: string; has_archive: boolean };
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
  isArchiveUrl(new URL(location.href));

function isArchiveUrl(url: URL) {
  return links.some(([path]) => url.pathname === path) && !url.searchParams.has("run");
}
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
  const active = useWorkspaceActive();
  useEffect(() => {
    if (!active) return;
    let live = true;
    read<T>(url)
      .then((value) => live && set({ url, value }))
      .catch((e) => live && set(previous => previous?.url === url
        ? { ...previous, error: e.message } : { url, error: e.message }));
    return () => {
      live = false;
    };
  }, [url, retry, active]);
  if (!data || data.url !== url) return <p role="status">Loading…</p>;
  return <>
    {data.error && (
      <p role="alert">
        {data.error}{" "}
        <button onClick={() => refresh(retry + 1)}>Try again</button>
      </p>
    )}
    {data.value !== undefined && children(data.value)}
  </>;
}
type Workspace = {
  key: string;
  url: URL;
  scroll?: [number, number];
  focus?: HTMLElement;
  media?: HTMLMediaElement[];
};

function workspace(url: URL): Workspace {
  const params = new URLSearchParams(url.search);
  params.delete("site");
  params.sort();
  return { key: url.pathname + "?" + params, url };
}

export function Archive() {
  return <Load<Site[]> url="/v2/sites">{sites => {
    const requested = new URLSearchParams(location.search).get("site");
    const current = sites.find(site => site.id === requested) ??
      sites.find(site => site.id === localStorage.getItem("archive.site")) ?? sites[0];
    return <ArchiveWorkspaces key={current?.id} sites={sites} current={current} />;
  }}</Load>;
}

function ArchiveWorkspaces({ sites, current }: { sites: Site[]; current?: Site }) {
  const site = current?.id ?? "";
  const admin = useRef<HTMLDialogElement>(null);
  const [createSite,setCreateSite] = useState(false);
  const [initial] = useState(() => workspace(new URL(location.href)));
  const [active, setActive] = useState(initial);
  const [open, setOpen] = useState([initial]);
  const entries = useRef(new Map([[initial.key, initial]]));
  const mounted = useRef(new Map<string, HTMLDivElement>());
  const selected = useRef(initial);
  const changed = useRef(false);
  const anchor = useRef(initial.url.hash);
  const route = active.url.pathname;
  const href = (path: string) => path + "?site=" + site;

  function show(next: Workspace, hash: string) {
    if (selected.current !== next) {
      const previous = selected.current;
      previous.scroll = [window.scrollX, window.scrollY];
      previous.media = Array.from(mounted.current.get(previous.key)?.querySelectorAll("video:not([data-workspace-clock]), audio") ?? [])
        .filter((media): media is HTMLMediaElement => media instanceof HTMLMediaElement && !media.paused && !media.ended);
      previous.media.forEach(media => media.pause());
      selected.current = next;
      setActive(next);
    }
    anchor.current = hash;
  }

  function lookup(url: URL, key?: string) {
    const next = workspace(url);
    const found = entries.current.get(key ?? next.key);
    if (found) return found;
    entries.current.set(next.key, next);
    setOpen(all => [...all, next]);
    return next;
  }

  useEffect(() => {
    const restoration = history.scrollRestoration;
    history.scrollRestoration = "manual";
    history.replaceState({ archiveWorkspace: initial.key }, "");
    const pop = () => {
      const url = new URL(location.href);
      show(lookup(url, history.state?.archiveWorkspace), url.hash);
    };
    window.addEventListener("popstate", pop);
    return () => {
      history.scrollRestoration = restoration;
      window.removeEventListener("popstate", pop);
    };
  }, [initial]);

  useLayoutEffect(() => {
    const frame = requestAnimationFrame(() => {
      const target = Array.from(mounted.current.get(active.key)?.querySelectorAll("[id]") ?? [])
        .find(element => "#" + element.id === anchor.current);
      if (target) target.scrollIntoView();
      else window.scrollTo(...(active.scroll ?? [0, 0]));
      if (!target) active.focus?.focus({ preventScroll: true });
      active.media?.forEach(media => {
        if (media.isConnected && !media.closest("[hidden]")) void media.play().catch(() => {});
      });
      active.media = [];
    });
    return () => cancelAnimationFrame(frame);
  }, [active]);

  function switchSite(id: string) {
    if (changed.current && !window.confirm("Switch sites? Unsaved work in these tabs will be cleared.")) return;
    localStorage.setItem("archive.site", id);
    location.assign(route + "?site=" + id);
  }

  function navigate(event: MouseEvent<HTMLDivElement>) {
    if (event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const link = (event.target as Element).closest<HTMLAnchorElement>("a[href]");
    if (!link || link.hasAttribute("download") || (link.target && link.target !== "_self")) return;
    const url = new URL(link.href);
    if (url.origin !== location.origin || !isArchiveUrl(url)) return;
    const destination = url.searchParams.get("site");
    if (destination && destination !== site) return;
    event.preventDefault();
    if (site) url.searchParams.set("site", site);
    const fallback = url.pathname === "/investigate" && link.hasAttribute("data-workspace-tab") &&
      !entries.current.has("/investigate?")
      ? [...entries.current.values()].reverse().find(entry => entry.url.pathname === "/investigate")
      : undefined;
    const next = link.getAttribute("href")?.startsWith("#") ? selected.current : fallback ?? lookup(url);
    const address = new URL(next.url);
    address.hash = url.hash;
    if (address.href !== location.href || next !== selected.current) {
      history.pushState({ archiveWorkspace: next.key }, "", address);
    }
    if (next === selected.current && url.hash) {
      Array.from(mounted.current.get(next.key)?.querySelectorAll("[id]") ?? [])
        .find(element => "#" + element.id === url.hash)?.scrollIntoView();
    }
    show(next, url.hash);
  }

  return (
    <div className="arc" onClick={navigate}>
      <aside>
        <a className="arcLogo" href={href("/")}><Aperture /> PersonReId</a>
        <nav>{links.map(([path, title, Icon]) => (
          <a key={path} href={href(path)} data-workspace-tab aria-current={route === path ? "page" : undefined}>
            <Icon />{title}
          </a>
        ))}</nav>
      </aside>
      <div className="desk">
        <div className="bar">
          <select aria-label="Active site" value={site} onChange={event => switchSite(event.target.value)}>
            {!site && <option value="">No sites</option>}
            {sites.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
          <span>{current?.timezone}</span>
          {current&&<button className="siteAdminButton" aria-label="Site administration" title="Site administration"
            onClick={()=>{setCreateSite(false);admin.current?.showModal();}}><Settings2/></button>}
          <button aria-label="Refresh" onClick={() => {
            if (!changed.current || window.confirm("Reload and clear unsaved work in these tabs?")) location.reload();
          }}><RefreshCw /></button>
        </div>
        {current && <dialog ref={admin} className="siteAdmin" aria-label="Site administration">
          <div className="line"><h2>Site administration</h2>
            <button aria-label="Close administration" onClick={()=>admin.current?.close()}><X/></button>
          </div>
          <div className="adminModes">
            <button aria-pressed={!createSite} onClick={()=>setCreateSite(false)}>Current site</button>
            <button aria-pressed={createSite} onClick={()=>setCreateSite(true)}>New site</button>
          </div>
          <SiteForm key={createSite?"new":current.id} current={createSite?undefined:current}
            beforeSave={()=>!changed.current || window.confirm("Saving reloads all tabs. Continue and discard unsaved edits?")}/>
        </dialog>}
        {open.map(entry => {
          const path = entry.url.pathname;
          const visible = entry === active;
          return <WorkspaceActive.Provider key={entry.key} value={visible}>
            <div hidden={!visible} inert={!visible} ref={element => {
              if (element) mounted.current.set(entry.key, element);
              else mounted.current.delete(entry.key);
            }} onFocusCapture={event => { entry.focus = event.target as HTMLElement; }}
              onChangeCapture={() => { changed.current = true; }}>
              {path === "/registry" ? <Registry current={current} /> :
                !current ? <section className="sheet"><h1>Connect your first archive</h1>
                  <a href="/registry">Set up a site and cameras ?</a></section> :
                path === "/investigate" ? <SearchPlan initial={site}
                  resume={entry.url.searchParams.get("request") || ""}
                  savedJourney={entry.url.searchParams.get("journey") || ""}
                  interval={{
                    camera: entry.url.searchParams.get("camera") || "",
                    start: entry.url.searchParams.get("start") || "",
                    end: entry.url.searchParams.get("end") || "",
                    zone: current.timezone,
                  }}
                  setRequestUrl={request => {
                    entry.url.hash = "";
                    entry.url.searchParams.set("site", site);
                    entry.url.searchParams.delete("journey");
                    if (request) entry.url.searchParams.set("request", request);
                    else entry.url.searchParams.delete("request");
                    if (selected.current === entry)
                      history.replaceState({ archiveWorkspace: entry.key }, "", entry.url);
                  }} /> :
                <section className="sheet">{path === "/storage" ?
                  <StoragePanel site={site} zone={current.timezone}
                    initialCamera={entry.url.searchParams.get("camera") || ""} /> :
                  path === "/history" ? <Past site={current} /> :
                  path === "/topology" ? <TopologyMap site={site} zone={current.timezone} /> :
                  <Load<Info> url={base(site)}>{info => <Cameras info={info} site={current}
                    coverage={path === "/coverage"} initialDay={entry.url.searchParams.get("day") || ""}
                    />}</Load>}
                </section>}
            </div>
          </WorkspaceActive.Provider>;
        })}
      </div>
    </div>
  );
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
  const workspaceActive = useWorkspaceActive();
  const suspended = useRef(false);
  const [offset, set] = useState(0);
  const [error, fail] = useState(false);
  const [open, show] = useState(false);
  const [eventTime, setEventTime] = useState(at);
  useLayoutEffect(() => {
    const dialog = ref.current;
    if (!workspaceActive && dialog?.open) {
      suspended.current = true;
      dialog.close();
    } else if (workspaceActive && open && dialog && !dialog.open) {
      dialog.showModal();
    }
  }, [open, workspaceActive]);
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
      <dialog ref={ref} onClose={() => {
        if (suspended.current) suspended.current = false;
        else show(false);
      }} className="viewer">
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
            autoPlay={workspaceActive}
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

function Cameras({ site, info, coverage, initialDay }: { site: Site; info: Info; coverage: boolean; initialDay: string }) {
  const [date, set] = useState(initialDay);
  const [filter, search] = useState("");
  const [locationFilter, setLocationFilter] = useState("");
  const [expanded, expand] = useState<string[]>([]);
  const [minute, choose] = useState("");
  const [locations, setLocations] = useState(info.locations);
  const [assignments, setAssignments] = useState<Record<string, string | null>>({});
  useEffect(() => {
    setLocations(info.locations);
    setAssignments({});
  }, [info]);
  const toggle = (id: string) =>
    expand((old) =>
      old.includes(id) ? old.filter((x) => x !== id) : [...old, id],
    );
  const cameras = info.cameras.map(camera => ({
    ...camera, location_id: camera.id in assignments ? assignments[camera.id] : camera.location_id,
  })).filter(camera =>
    camera.name.toLowerCase().includes(filter.trim().toLowerCase()) &&
    (!locationFilter || (camera.location_id ?? "unassigned") === locationFilter)
  );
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
                <select aria-label="Filter by location" value={locationFilter}
                  onChange={event => setLocationFilter(event.target.value)}>
                  <option value="">All locations</option>
                  <option value="unassigned">Unassigned</option>
                  {locations.map(place => <option key={place.id} value={place.id}>{place.name}</option>)}
                </select>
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
              {info.sources.some(source => source.adapter === "local-folder") && <details className="source-health"><summary>Recording folder status</summary>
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
              </details>}
              {coverage && (
                <p>
                  Open a camera to see searchable footage, footage still waiting for indexing, and gaps in the recording. Times use {site.timezone}.
                </p>
              )}
              {coverage ? <div className="timeline">
                {cameras.map((c) => {
                  const list = clips.filter((x) => x.camera === c.id);
                  const start = millis(data.start);
                  const end = millis(data.end);
                  const gaps = missingIntervals(start, end, list.map(clip => ({start: millis(clip.start), end: millis(clip.end)})));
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
                          {!x.issue && (() => {
                            const start = Math.max(millis(x.start), millis(data.start));
                            const end = Math.min(millis(x.end), millis(data.end));
                            const rows = [
                              ...x.segments.map(segment => ({
                                start: Math.max(start, millis(segment.starts_at)),
                                end: Math.min(end, millis(segment.ends_at)), segment,
                              })),
                              ...missingIntervals(start, end, x.segments.map(segment => ({
                                start: millis(segment.starts_at), end: millis(segment.ends_at),
                              }))).map(span => ({ ...span, segment: undefined })),
                            ].filter(row => row.end > row.start).sort((a, b) => a.start - b.start);
                            return <ul className="coverage-intervals">{rows.map(({ start, end, segment }) => {
                              const from = new Date(start).toISOString(), to = new Date(end).toISOString();
                              const label = segment ? indexState(segment) : "Waiting for indexing";
                              const params = new URLSearchParams({site: site.id, camera: c.id, start: from, end: to});
                              return <li key={from}>
                                <strong>{clock(from, site.timezone)} ? {clock(to, site.timezone)}</strong>
                                <span>{label}</span>
                                {label === "Searchable" && <a href={"/investigate?" + params}>Search this interval</a>}
                                {segment?.stages && <details><summary>Details</summary>
                                  <p>{Object.entries(segment.stages).map(([key, value]) => key + " " + value).join(" ? ")}</p>
                                </details>}
                              </li>;
                            })}</ul>;
                          })()}
                        </div>
                      ))
                    : [];
                  return (
                      <details
                        key={c.id}
                        className="panel"
                        open={expanded.includes(c.id)}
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
                        {intervals.length ? intervals : <p>No footage for this selection</p>}
                        {expanded.includes(c.id) && !minute && gaps.length > 0 && <details className="coverage-gaps">
                          <summary>Recording gaps ({gaps.length})</summary>
                          <ul>{gaps.map(gap => <li key={gap.start}>
                            {clock(new Date(gap.start).toISOString(), site.timezone)} ? {gap.end === end ? "end of day" : clock(new Date(gap.end).toISOString(), site.timezone)} ? No recorded footage
                          </li>)}</ul>
                        </details>}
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
                          {" · "}{indexState(segment)}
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
  prompt: string | null;
  input_mode?: string;
  review_expired?: boolean;
  saved_journey_id?: string | null;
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
                  <span className="status-pill">{inputLabel(j.input_mode)}</span>
                  <strong>{j.prompt || "Search by photo"}</strong>
                  <a
                    className="watch"
                    href={"/investigate?site=" + site.id + "&request=" + j.id}
                  >
                    Review →
                  </a>
                  {j.saved_journey_id && <a className="watch" href={"/investigate?" + new URLSearchParams({
                    site: site.id, request: j.id, journey: j.saved_journey_id,
                  })}>Open saved journey</a>}
                </div>
                <p>
                  {when(j.start)} – {when(j.end)}
                </p>
                <span>
                  Submitted {when(j.created_at)} ·{" "}
                  {["cancelled", "paused"].includes(j.state)
                    ? j.state
                    : j.review_expired || j.evicted
                      ? "Expired"
                      : j.failed
                        ? "Issues"
                        : j.done === j.total
                          ? "Search finished"
                          : "In progress"}{" "}
                  · {j.done}/{j.total} jobs complete
                </span>
                <details><summary>Details</summary>
                  <p>{j.done} of {j.total} processing jobs complete ? {j.failed} with issues</p>
                </details>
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
