import { FindPerson, usePresentation } from "./paused-frame";
import { indexState, minuteOnDay, type Segment } from "./archive-coverage";
import { useWorkspaceActive } from "./workspace-active";
import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";

export type Place = { id: string; name: string; parent_id: string | null };
type Camera = { id: string; name: string; location_id: string | null };
type Clip = { id: string; camera: string; start: string; end: string; issue: string | null; native: boolean; segments?: Segment[] };
type TimedClip = Clip & { from: number; to: number };
type Day = { start: string; end: string; recordings: Clip[] };
const CLIP_MS = 12_000;

function archiveTime(at: number, zone: string) {
  return timeFormatter(zone).format(at);
}

const clocks = new Map<string, Intl.DateTimeFormat>();
function timeFormatter(zone: string) {
  let formatter = clocks.get(zone);
  if (!formatter) {
    formatter = new Intl.DateTimeFormat("en-GB", {
      timeZone: zone, hourCycle: "h23", hour: "2-digit", minute: "2-digit", second: "2-digit",
    });
    clocks.set(zone, formatter);
  }
  return formatter;
}

function ClockVideo({ url, target, playing, onError, presentation }: {
  presentation: ReturnType<typeof usePresentation>;
  url: string; target: number; playing: boolean; onError: () => void;
}) {
  const ref = presentation.video;
  const [status, setStatus] = useState("Loading preview");
  const playRejected = useRef(false);
  const latest = useRef({ target, playing });
  latest.current = { target, playing };

  function sync(video: HTMLVideoElement) {
    const { target, playing } = latest.current;
    if (!playing && !video.paused) video.pause();
    if (video.readyState < 1 || !Number.isFinite(video.duration)) return;
    const correct = Math.max(0, Math.min(target, video.duration - 0.02));
    if (!video.seeking && Math.abs(video.currentTime - correct) > (playing ? 0.24 : 0.04)) {
      video.currentTime = correct;
      return;
    }
    if (playing && video.paused && !video.seeking && video.readyState >= 2 && !playRejected.current) {
      playRejected.current = true;
      void video.play().then(() => { playRejected.current = false; }, () => {
        if (ref.current === video && latest.current.playing) setStatus("Press Play all to retry");
      });
    }
  }

  useEffect(() => {
    const video = ref.current;
    if (!video) return;
    video.src = url;
    return () => {
      video.pause();
      video.removeAttribute("src");
      video.load();
    };
  }, [url]);
  useEffect(() => { playRejected.current = false; }, [playing]);
  useEffect(() => { if (ref.current) sync(ref.current); }, [target, playing]);

  return <>
    <video data-workspace-clock ref={presentation.connect} muted playsInline preload="metadata"
      onLoadedMetadata={event => sync(event.currentTarget)}
      onCanPlay={event => { setStatus(""); sync(event.currentTarget); }}
      onSeeked={event => sync(event.currentTarget)}
      onPlaying={() => setStatus("")}
      onWaiting={() => setStatus("Buffering")}
      onError={onError}/>
    {status && <span className="previewStatus">{status}</span>}
  </>;
}

function RecordingView({ site, clip, time, playing, compact, presentation }: {
  presentation: ReturnType<typeof usePresentation>;
  site: string; clip: TimedClip; time: number; playing: boolean; compact: boolean;
}) {
  const [fallback, setFallback] = useState(compact || !clip.native);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const elapsed = Math.max(0, time - clip.from);
  const chunk = Math.floor(elapsed / CLIP_MS) * CLIP_MS;
  const offset = fallback ? chunk : 0;
  const base = "/v2/sites/" + site + "/archive/" + clip.id;
  const url = fallback ? base + "/playback?preview=true&seconds=12&offset=" + offset / 1000
    : base + "/stream";

  if (failed) return <div className="previewMessage">
    <span>Preview unavailable</span>
    <button type="button" onClick={() => {
      setAttempt(old => old + 1);
      setFallback(compact || !clip.native);
      setFailed(false);
    }}>Retry preview</button>
  </div>;
  return <ClockVideo presentation={presentation} key={attempt + ":" + url} url={url} playing={playing}
    target={(elapsed - offset) / 1000}
    onError={() => { if (fallback) setFailed(true); else setFallback(true); }}/>;
}

async function update<T>(url: string, body: object): Promise<T> {
  const response = await fetch(url, {
    method: "PUT", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(typeof data?.detail === "string" ? data.detail : "Could not save the location.");
  }
  return data;
}

function LocationEditor({ site, camera, places, save }: {
  site: string; camera: Camera; places: Place[];
  save: (location: Place | null, assignment?: string | null) => void;
}) {
  const place = places.find(item => item.id === camera.location_id);
  const [editing, setEditing] = useState(false);
  const [choice, setChoice] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const base = "/v2/sites/" + site;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (choice === "rename" && place) {
        const location = await update<Place>(base + "/locations/" + place.id,
          { name, parent_id: place.parent_id });
        save(location);
      } else {
        const result = await update<{ location_id: string | null; location: Place | null }>(
          base + "/cameras/" + camera.id + "/location",
          choice === "new" ? { new_location_name: name } : { location_id: choice || null },
        );
        save(result.location, result.location_id);
      }
      setEditing(false);
    } catch (error) {
      setError(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  if (!editing) return <button type="button" className="locationAction" onClick={() => {
    setChoice(camera.location_id || "");
    setName(place?.name || "");
    setError("");
    setEditing(true);
  }}>{place ? place.name + " · Edit location" : "Assign location"}</button>;
  return <form className="cameraLocation" onSubmit={submit}>
    <label>Location for {camera.name}
      <select value={choice} disabled={busy} onChange={event => {
        setChoice(event.target.value);
        setName(event.target.value === "rename" ? place?.name || "" : "");
      }}>
        <option value="">Unassigned</option>
        {places.map(item => <option key={item.id} value={item.id}>
          {places.find(parent => parent.id === item.parent_id)?.name
            ? places.find(parent => parent.id === item.parent_id)?.name + " / " : ""}
          {item.name}
        </option>)}
        <option value="new">Create a location</option>
        {place && <option value="rename">Rename {place.name}</option>}
      </select>
    </label>
    {(choice === "new" || choice === "rename") && <label>Location name
      <input value={name} required maxLength={100} disabled={busy}
        onChange={event => setName(event.target.value)}/>
    </label>}
    {choice === "rename" && <small>This changes the name for every camera assigned to this location.</small>}
    {error && <p role="alert">{error}</p>}
    <div className="wallControls">
      <button className="watch" disabled={busy}>Save location</button>
      <button type="button" disabled={busy} onClick={() => setEditing(false)}>Cancel</button>
    </div>
  </form>;
}

function TilePreview({ site, clip, time, playing, compact, label, zone }: {
  site: string; clip: TimedClip; time: number; playing: boolean; compact: boolean; label: string; zone: string;
}) {
  const presentation = usePresentation();
  const base = "/v2/sites/" + site + "/archive/" + clip.id;
  const offset = Math.floor(Math.max(0,time - clip.from) / CLIP_MS) * CLIP_MS / 1000;
  return <>
    <div className="still">
      <RecordingView presentation={presentation} site={site} clip={clip} time={time}
        playing={playing} compact={compact}/>
      <time>{archiveTime(time, zone)}</time>
    </div>
    {!playing && <FindPerson presentation={presentation} camera={label} start={clip.start}
      end={clip.end} base={base} offset={offset} seconds={12}
      native={true}/>}
  </>;
}

export function CameraWall({ site, zone, day, minute, cameras, locations, saveLocation, details }: {
  site: string; zone: string; day: Day; minute: string; cameras: Camera[]; locations: Place[];
  details: (camera: Camera, time: number) => ReactNode;
  saveLocation: (camera: string, place: Place | null, assignment?: string | null) => void;
}) {
  const workspaceActive = useWorkspaceActive();
  const timeline = useMemo(() => {
    const start = minuteOnDay(day, minute, zone);
    const endOfDay = Date.parse(day.end);
    const byCamera = new Map<string, TimedClip[]>();
    let first = endOfDay;
    let last = start ?? endOfDay;
    for (const clip of day.recordings) {
      const from = Date.parse(clip.start);
      const to = Date.parse(clip.end);
      const list = byCamera.get(clip.camera) || [];
      list.push({ ...clip, from, to });
      byCamera.set(clip.camera, list);
      if (!clip.issue && start !== null && to > start && from < endOfDay) {
        first = Math.min(first, Math.max(from, start));
        last = Math.max(last, Math.min(to, endOfDay));
      }
    }
    for (const list of byCamera.values()) list.sort((a, b) => a.from - b.from);
    const usable = first < last;
    const beginning = minute && start !== null ? start : usable ? first : Date.parse(day.start);
    return { byCamera, start: beginning, end: usable ? last : beginning, usable, validMinute: start !== null };
  }, [day, minute, zone]);

  const [time, setTime] = useState(timeline.start);
  const [playing, setPlaying] = useState(timeline.usable);
  const anchor = useRef({ time: timeline.start, at: performance.now() });
  const [size, setSize] = useState(8);
  const [compact, setCompact] = useState(false);
  const [page, setPage] = useState(0);
  const [focus, setFocus] = useState<string>();
  const last = Math.max(timeline.start, timeline.end - 1);
  const focused = cameras.find(camera => camera.id === focus);
  const pageCount = Math.max(1, Math.ceil(cameras.length / size));
  const currentPage = Math.min(page, pageCount - 1);
  const visible = focused ? [focused] : cameras.slice(currentPage * size, (currentPage + 1) * size);

  useEffect(() => {
    if (!playing || !workspaceActive) return;
    anchor.current.at = performance.now();
    const timer = window.setInterval(() => {
      const at = anchor.current.time + performance.now() - anchor.current.at;
      setTime(Math.min(at, last));
      if (at >= timeline.end) setPlaying(false);
    }, 100);
    return () => {
      window.clearInterval(timer);
      anchor.current.time = Math.min(last, anchor.current.time + performance.now() - anchor.current.at);
    };
  }, [playing, timeline.end, last, workspaceActive]);

  function move(at: number) {
    const value = Math.max(timeline.start, Math.min(last, at));
    anchor.current = { time: value, at: performance.now() };
    setTime(value);
  }

  if (!cameras.length) return null;
  return <>
    <section className="wallPanel" aria-label="Synchronized playback">
      <div className="wallControls">
        <button className="action" disabled={!timeline.usable} onClick={() => {
          if (playing) {
            move(anchor.current.time + performance.now() - anchor.current.at);
            setPlaying(false);
          } else {
            move(time >= last ? timeline.start : time);
            setPlaying(true);
          }
        }}>{playing ? "Pause all" : "Play all"}</button>
        <button disabled={!timeline.usable} onClick={() => move(timeline.start)}>Restart</button>
        {playing && timeline.usable && <small>Pause to select a person in a camera.</small>}
        <time className="wallClock" dateTime={new Date(time).toISOString()}>{archiveTime(time, zone)}</time>
        <small>{zone}</small>
        <button onClick={() => setFocus(undefined)} hidden={!focused}>Back to grid</button>
        {!focused && <>
          <label>Preview quality <select value={compact ? "small" : "auto"}
            onChange={event => setCompact(event.target.value === "small")}>
            <option value="auto">Automatic</option><option value="small">480 px</option>
          </select></label>
          <label>Cameras per page <select value={size} onChange={event => {
            setSize(Number(event.target.value)); setPage(0);
          }}><option>1</option><option>4</option><option>8</option></select></label>
          {pageCount > 1 && <>
            <button disabled={!currentPage} onClick={() => setPage(currentPage - 1)}>Previous cameras</button>
            <span>{currentPage + 1} / {pageCount}</span>
            <button disabled={currentPage + 1 === pageCount} onClick={() => setPage(currentPage + 1)}>Next cameras</button>
          </>}
        </>}
      </div>
      <label className="wallSeek">Visible playback range
        <input type="range" aria-label="Archive position" min={0}
          max={Math.ceil((last - timeline.start) / 100)}
          step={1} value={Math.round((time - timeline.start) / 100)}
          aria-valuetext={archiveTime(time, zone)} disabled={!timeline.usable}
          onChange={event => move(timeline.start + 100 * Number(event.target.value))}/>
        <span className="line">
          <time>{archiveTime(timeline.start, zone)}</time>
          <time>{archiveTime(timeline.end, zone)}</time>
        </span>
      </label>
      {!timeline.validMinute && <p>This local minute does not occur on the selected day.</p>}
    </section>
    <div className={"walls" + (focused ? " wallFocus" : size === 1 ? " wallSingle" : "")}>
      {visible.map(camera => {
        const list = timeline.byCamera.get(camera.id) || [];
        const active = list.filter(clip => clip.from <= time && time < clip.to);
        const playable = active.filter(clip => !clip.issue);
        const clip = playable.length === 1 ? playable[0] : undefined;
        const next = list.find(item => item.from > time && !item.issue);
        const message = playable.length > 1 ? "Overlapping recordings. Open a recording below."
          : active[0]?.issue || (next ? "Next footage at " + archiveTime(next.from, zone)
            : list.length ? "No footage at this time" : "No recording on this day");
        return <article key={camera.id} className="cameraTile">
          {clip ? <TilePreview key={clip.id + ":" + (compact && !focused)} site={site} clip={clip}
            time={time} playing={playing && workspaceActive} compact={compact && !focused}
            label={camera.name} zone={zone}/> : <div className="still"><span>{message}</span></div>}
          <div className="tileInfo">
            <div className="line">
              <strong>{camera.name}</strong>
              {size > 1 && !focused && <button className="watch" type="button"
                onClick={() => setFocus(camera.id)} aria-label={"Expand " + camera.name}>Expand</button>}
            </div>
            <div className="camera-readiness">
              <span>{clip ? "Can play" : "Cannot play at this time"}</span>
              <span>{clip?.segments?.some(segment =>
                Date.parse(segment.starts_at) <= time && time < Date.parse(segment.ends_at)
                && indexState(segment) === "Searchable")
                ? "Ready to search" : "Not searchable at this time"}</span>
            </div>
            <LocationEditor site={site} camera={camera} places={locations}
              save={(place, assignment) => saveLocation(camera.id, place, assignment)}/>
            {details(camera, time)}
          </div>
        </article>;
      })}
    </div>
  </>;
}
