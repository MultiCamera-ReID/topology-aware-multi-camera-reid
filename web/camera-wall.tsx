import { FindPerson, usePresentation } from "./paused-frame";
import { indexState, minuteOnDay, type Segment } from "./archive-coverage";
import { useWorkspaceActive } from "./workspace-active";
import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";

export type Place = { id: string; name: string; parent_id: string | null };
type Camera = { id: string; name: string; location_id: string | null };
type Clip = { id: string; camera: string; start: string; end: string; issue: string | null; native: boolean; segments?: Segment[] };
type TimedClip = Clip & { from: number; to: number };
type Day = { start: string; end: string; recordings: Clip[] };
const PREVIEW_TIMEOUT_MS = 15_000;
const CLIP_MS = 12_000;
const MAX_LIVE_DECODERS = 8;
const LAYOUT_OPTIONS = [1, 4, 8, 9, 16, 25] as const;
const SPEED_OPTIONS = [0.5, 1, 1.5, 2] as const;

function archiveTime(at: number, zone: string) {
  return timeFormatter(zone).format(at);
}

function archiveDate(at: number, zone: string) {
  let formatter = dateFormatters.get(zone);
  if (!formatter) {
    formatter = new Intl.DateTimeFormat("en-GB", {
      timeZone: zone, day: "2-digit", month: "short", year: "numeric",
    });
    dateFormatters.set(zone, formatter);
  }
  return formatter.format(at);
}

const clocks = new Map<string, Intl.DateTimeFormat>();
const dateFormatters = new Map<string, Intl.DateTimeFormat>();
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

function useInView() {
  const ref = useRef<HTMLElement>(null);
  const [inView, setInView] = useState(true);
  useEffect(() => {
    const node = ref.current;
    if (!node || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(
      entries => {
        const entry = entries[0];
        if (entry) setInView(entry.isIntersecting);
      },
      { rootMargin: "120px 0px", threshold: 0.01 },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return { ref, inView };
}

function ClockVideo({ url, target, playing, speed, staggerMs = 0, onError, onWaitingChange, presentation }: {
  presentation: ReturnType<typeof usePresentation>;
  onWaitingChange: (waiting: boolean) => void;
  url: string; target: number; playing: boolean; speed: number; staggerMs?: number; onError: () => void;
}) {
  const ref = presentation.video;
  const [status, setStatus] = useState("Loading preview");
  const playRejected = useRef(false);
  const active = useWorkspaceActive();
  const waiting = status === "Loading preview" || status === "Buffering";
  useEffect(() => onWaitingChange(waiting), [waiting, onWaitingChange]);
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!active || !waiting) return;
    const hint = window.setTimeout(() => setSlow(true), 3000);
    return () => {
      window.clearTimeout(hint);
      setSlow(false);
    };
  }, [active, waiting]);
  const latest = useRef({ target, playing, speed });
  latest.current = { target, playing, speed };

  function sync(video: HTMLVideoElement) {
    const { target, playing, speed } = latest.current;
    if (video.playbackRate !== speed) video.playbackRate = speed;
    if (!playing && !video.paused) video.pause();
    if (video.readyState < 1 || !Number.isFinite(video.duration)) return;
    const correct = Math.max(0, Math.min(target, video.duration - 0.02));
    if (!video.seeking && Math.abs(video.currentTime - correct) > (playing ? 0.24 * Math.max(1, speed) : 0.04)) {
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
    let timer = 0;
    if (staggerMs > 0) {
      timer = window.setTimeout(() => {
        if (ref.current === video) video.src = url;
      }, staggerMs);
    } else {
      video.src = url;
    }
    return () => {
      window.clearTimeout(timer);
      video.pause();
      video.removeAttribute("src");
      video.load();
    };
  }, [url, staggerMs]);
  useEffect(() => { playRejected.current = false; }, [playing]);
  useEffect(() => { if (ref.current) sync(ref.current); }, [target, playing, speed]);

  return <>
    <video data-workspace-clock ref={presentation.connect} muted playsInline preload="metadata"
      onLoadedMetadata={event => sync(event.currentTarget)}
      onCanPlay={event => { setStatus(""); sync(event.currentTarget); }}
      onSeeked={event => sync(event.currentTarget)}
      onPlaying={() => setStatus("")}
      onWaiting={() => setStatus("Buffering")}
      onError={onError}/>
    {status && <span className="previewStatus previewLoading" role="status">
      {slow && waiting ? "Still loading footage..." : status}
    </span>}
  </>;
}

// A stalled preview must time out even as playback advances to the next URL.
function usePreviewDeadline(waiting: boolean, setFailed: (failed: boolean) => void) {
  const active = useWorkspaceActive();
  useEffect(() => {
    if (!active || !waiting) return;
    const timer = window.setTimeout(() => setFailed(true), PREVIEW_TIMEOUT_MS);
    return () => window.clearTimeout(timer);
  }, [active, waiting, setFailed]);
}

function RecordingView({ site, clip, time, playing, speed, compact, staggerMs = 0, presentation }: {
  presentation: ReturnType<typeof usePresentation>;
  site: string; clip: TimedClip; time: number; playing: boolean; speed: number; compact: boolean; staggerMs?: number;
}) {
  const [waiting, setWaiting] = useState(true);
  const [fallback, setFallback] = useState(compact || !clip.native);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  usePreviewDeadline(waiting && !failed, setFailed);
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
  return <ClockVideo onWaitingChange={setWaiting} presentation={presentation} key={attempt + ":" + url} url={url} playing={playing}
    speed={speed} target={(elapsed - offset) / 1000} staggerMs={staggerMs}
    onError={() => { if (fallback) setFailed(true); else setFallback(true); }}/>;
}

function LightPosterPreview({ site, clip, time, playing, inView }: {
  inView: boolean;
  site: string; clip: TimedClip; time: number; playing: boolean;
}) {
  // Poster frames stay bounded when >8 tiles are visible so browser decoders never saturate.
  const elapsedSec = Math.floor(Math.max(0, time - clip.from) / 1000);
  const bucketSec = playing ? Math.floor(elapsedSec / 3) * 3 : elapsedSec;
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const url = `/v2/sites/${site}/archive/${clip.id}/playback?poster=true&preview=true&seconds=1&offset=${bucketSec}${attempt ? "&r=" + attempt : ""}`;

  const [loaded, setLoaded] = useState("");
  usePreviewDeadline(inView && !failed && loaded !== url, setFailed);

  if (failed) return <div className="previewMessage">
    <span>Light preview unavailable</span>
    <button type="button" onClick={() => { setAttempt(n => n + 1); setFailed(false); }}>Retry preview</button>
  </div>;
  return <>
    <img key={url} src={url} alt="" loading="lazy" decoding="async" onLoad={() => setLoaded(url)} onError={() => setFailed(true)}/>
    <span className="previewStatus lightPreviewBadge">{loaded === url ? "Light preview" : "Loading preview"}</span>
  </>;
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

function TilePreview({
  site, clip, time, playing, speed, compact, lightOnly, inView, label, locationName, zone,
  canToggleExpand, onToggleExpand, suspendLive, staggerMs,
}: {
  site: string; clip: TimedClip; time: number; playing: boolean; speed: number;
  compact: boolean; lightOnly: boolean; inView: boolean; label: string; locationName?: string;
  zone: string; canToggleExpand: boolean; onToggleExpand: () => void; suspendLive: boolean; staggerMs: number;
}) {
  const presentation = usePresentation();
  const base = "/v2/sites/" + site + "/archive/" + clip.id;
  const offset = Math.floor(Math.max(0, time - clip.from) / CLIP_MS) * CLIP_MS / 1000;
  const livePlaying = playing && inView;
  return <>
    <div
      className="still"
      role={canToggleExpand ? "button" : undefined}
      tabIndex={canToggleExpand ? 0 : undefined}
      aria-label={canToggleExpand ? `Toggle full view for ${label}` : undefined}
      title={canToggleExpand ? "Double-click or press Enter to expand" : undefined}
      onDoubleClick={canToggleExpand ? onToggleExpand : undefined}
      onKeyDown={canToggleExpand ? event => {
        if (event.target !== event.currentTarget) return;
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onToggleExpand();
        }
      } : undefined}
    >
      {suspendLive ? (
        <span className="previewStatus">Playback dialog open</span>
      ) : lightOnly ? (
        <LightPosterPreview inView={inView} site={site} clip={clip} time={time} playing={livePlaying}/>
      ) : (
        <RecordingView presentation={presentation} site={site} clip={clip} time={time}
          playing={livePlaying} speed={speed} compact={compact} staggerMs={staggerMs}/>
      )}
      {!lightOnly && !inView && playing && (
        <span className="previewStatus">Paused off-screen</span>
      )}
      <span className="tileOverlay">{label}{locationName ? " · " + locationName : ""}</span>
      <time>{archiveTime(time, zone)}</time>
    </div>
    {!playing && !lightOnly && <FindPerson presentation={presentation} camera={label} start={clip.start}
      end={clip.end} base={base} offset={offset} seconds={12}
      native={true}/>}
    {!playing && lightOnly && <button type="button" className="watch" onClick={onToggleExpand}>
      Expand to select person
    </button>}
  </>;
}

function buildGapSegments(cameras: Camera[], byCamera: Map<string, TimedClip[]>, start: number, end: number) {
  if (!cameras.length || end <= start) return [];
  const edges = new Set<number>([start, end]);
  for (const cam of cameras) {
    for (const clip of byCamera.get(cam.id) || []) {
      if (clip.issue) continue;
      if (clip.from > start && clip.from < end) edges.add(clip.from);
      if (clip.to > start && clip.to < end) edges.add(clip.to);
    }
  }
  const sorted = [...edges].sort((a, b) => a - b);
  const segments: { start: number; end: number; state: "full" | "partial" | "gap" }[] = [];
  for (let i = 0; i < sorted.length - 1; i++) {
    const a = sorted[i], b = sorted[i + 1];
    if (b <= a) continue;
    let covered = 0;
    for (const cam of cameras) {
      const has = (byCamera.get(cam.id) || []).some(c => !c.issue && c.from <= a && c.to >= b);
      if (has) covered++;
    }
    const state = covered === cameras.length ? "full" : covered > 0 ? "partial" : "gap";
    const prev = segments.at(-1);
    if (prev && prev.state === state) prev.end = b;
    else segments.push({ start: a, end: b, state });
  }
  return segments;
}

function CameraWallTile({
  site, zone, camera, locationName, locations, clip, message, time, playing, speed,
  compact, lightOnly, focused, size, suspendLive, staggerMs, saveLocation, onToggleExpand, details,
}: {
  site: string; zone: string; camera: Camera; locationName?: string; locations: Place[];
  clip?: TimedClip; message: string; time: number; playing: boolean; speed: number;
  compact: boolean; lightOnly: boolean; focused: boolean; size: number; suspendLive: boolean; staggerMs: number;
  saveLocation: (camera: string, place: Place | null, assignment?: string | null) => void;
  onToggleExpand: () => void;
  details: (camera: Camera, time: number) => ReactNode;
}) {
  const { ref, inView } = useInView();
  const canToggleExpand = size > 1 || focused;
  const dense = !focused && size >= 9;
  return <article ref={ref} className={"cameraTile" + (dense ? " denseTile" : "")} data-light-preview={lightOnly || undefined}>
    {clip ? <TilePreview key={clip.id + ":" + (compact && !focused) + ":" + lightOnly} site={site} clip={clip}
      time={time} playing={playing} speed={speed} compact={compact && !focused}
      lightOnly={lightOnly} inView={inView} label={camera.name} locationName={locationName}
      zone={zone} canToggleExpand={canToggleExpand} onToggleExpand={onToggleExpand} suspendLive={suspendLive} staggerMs={staggerMs}/>
      : <div className="still"
          role={canToggleExpand ? "button" : undefined}
          tabIndex={canToggleExpand ? 0 : undefined}
          onDoubleClick={canToggleExpand ? onToggleExpand : undefined}
          onKeyDown={canToggleExpand ? event => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              onToggleExpand();
            }
          } : undefined}>
          <span>{message}</span>
          <span className="tileOverlay">{camera.name}{locationName ? " · " + locationName : ""}</span>
          <time>{archiveTime(time, zone)}</time>
        </div>}
    <div className="tileInfo">
      <div className="line">
        <strong>{camera.name}</strong>
        {size > 1 && !focused && <button className="watch" type="button"
          onClick={onToggleExpand} aria-label={"Expand " + camera.name}>Expand</button>}
      </div>
      {!dense && <>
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
      </>}
      {dense && <div className="camera-readiness">
        <span>{clip ? (lightOnly ? "Light preview" : "Can play") : "No footage"}</span>
        <span>{locationName ?? "Unassigned"}</span>
      </div>}
    </div>
  </article>;
}

export function CameraWall({ site, zone, day, minute, cameras, locations, saveLocation, details }: {
  site: string; zone: string; day: Day; minute: string; cameras: Camera[]; locations: Place[];
  details: (camera: Camera, time: number) => ReactNode;
  saveLocation: (camera: string, place: Place | null, assignment?: string | null) => void;
}) {
  const workspaceActive = useWorkspaceActive();
  const wallRef = useRef<HTMLDivElement>(null);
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
  const [viewerOpen, setViewerOpen] = useState(false);
  const [speed, setSpeed] = useState<number>(1);
  const anchor = useRef({ time: timeline.start, at: performance.now() });
  const [size, setSize] = useState<number>(8);
  const [compact, setCompact] = useState(false);
  const [page, setPage] = useState(0);
  const [focus, setFocus] = useState<string>();
  const [isFullscreen, setIsFullscreen] = useState(false);

  const last = Math.max(timeline.start, timeline.end - 1);
  const focused = cameras.find(camera => camera.id === focus);
  const pageCount = Math.max(1, Math.ceil(cameras.length / size));
  const currentPage = Math.min(page, pageCount - 1);
  const visible = focused ? [focused] : cameras.slice(currentPage * size, (currentPage + 1) * size);
  const effectiveCompact = compact || size > MAX_LIVE_DECODERS;
  const locationMap = useMemo(() => new Map(locations.map(item => [item.id, item.name])), [locations]);
  const gapSegments = useMemo(
    () => buildGapSegments(visible, timeline.byCamera, timeline.start, timeline.end),
    [visible, timeline.byCamera, timeline.start, timeline.end],
  );
  const gapCount = gapSegments.filter(s => s.state !== "full").length;

  useEffect(() => {
    const onFs = () => setIsFullscreen(document.fullscreenElement === wallRef.current);
    document.addEventListener("fullscreenchange", onFs);
    return () => document.removeEventListener("fullscreenchange", onFs);
  }, []);

  useEffect(() => {
    if (!focused) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !document.querySelector("dialog[open]")) {
        setFocus(undefined);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [focused]);

  useEffect(() => {
    const onViewer = () => setViewerOpen(Boolean(document.querySelector("dialog.viewer[open]")));
    window.addEventListener("archive-viewer-change", onViewer);
    return () => window.removeEventListener("archive-viewer-change", onViewer);
  }, []);

  useEffect(() => {
    if (!playing || !workspaceActive || viewerOpen) return;
    anchor.current = { time: anchor.current.time, at: performance.now() };
    const timer = window.setInterval(() => {
      const at = anchor.current.time + (performance.now() - anchor.current.at) * speed;
      setTime(Math.min(at, last));
      if (at >= timeline.end) setPlaying(false);
    }, 100);
    return () => {
      window.clearInterval(timer);
      anchor.current.time = Math.min(last, anchor.current.time + (performance.now() - anchor.current.at) * speed);
    };
  }, [playing, timeline.end, last, workspaceActive, viewerOpen, speed]);

  function move(at: number) {
    const value = Math.max(timeline.start, Math.min(last, at));
    anchor.current = { time: value, at: performance.now() };
    setTime(value);
  }

  function changeSpeed(next: number) {
    const current = playing ? anchor.current.time + (performance.now() - anchor.current.at) * speed : time;
    move(current);
    setSpeed(next);
  }

  async function toggleFullscreen() {
    if (document.fullscreenElement === wallRef.current) {
      await document.exitFullscreen?.();
    } else if (wallRef.current?.requestFullscreen) {
      await wallRef.current.requestFullscreen();
    }
  }

  if (!cameras.length) return null;
  let liveDecodersUsed = 0;
  const wallClass = "walls"
    + (focused ? " wallFocus" : size === 1 ? " wallSingle" : size === 9 ? " wallSize9" : size === 16 ? " wallSize16" : size === 25 ? " wallSize25" : "");

  return <div ref={wallRef} className="wallContainer">
    <section className="wallPanel" aria-label="Synchronized playback">
      <div className="wallControls">
        <button className="action" disabled={!timeline.usable}
          title={playing ? "Pause playback (indexing continues)" : "Play recorded archive"}
          onClick={() => {
            if (playing) {
              move(anchor.current.time + (performance.now() - anchor.current.at) * speed);
              setPlaying(false);
            } else {
              move(time >= last ? timeline.start : time);
              setPlaying(true);
            }
          }}>{playing ? "Pause all" : "Play all"}</button>
        <button type="button" disabled={!timeline.usable} onClick={() => move(timeline.start)}>Restart</button>
        <div className="wallClockGroup">
          <span className="wallRecordedBadge">Recorded footage</span>
          <time className="wallClock" dateTime={new Date(time).toISOString()}>{archiveTime(time, zone)}</time>
          <small>{archiveDate(time, zone)} · {zone}</small>
        </div>
        <label className="wallSpeedLabel">Speed{" "}
          <select aria-label="Playback speed" value={speed} onChange={event => changeSpeed(Number(event.target.value))}>
            {SPEED_OPTIONS.map(option => <option key={option} value={option}>{option}×</option>)}
          </select>
        </label>
        <button type="button" onClick={() => void toggleFullscreen()} aria-label={isFullscreen ? "Exit fullscreen" : "Enter wall fullscreen"}>
          {isFullscreen ? "Exit fullscreen" : "Fullscreen"}
        </button>
        {focused && <button type="button" onClick={() => setFocus(undefined)}>Back to grid</button>}
        {!focused && <>
          <label>Cameras per page{" "}
            <select value={size} onChange={event => {
              setSize(Number(event.target.value)); setPage(0);
            }}>
              {LAYOUT_OPTIONS.map(option => <option key={option} value={option}>{option}</option>)}
            </select>
          </label>
          <details className="wallSettings">
            <summary>Quality</summary>
            <div className="wallSettingsBody">
              <label>Preview quality{" "}
                <select value={effectiveCompact ? "small" : "auto"}
                  disabled={size > MAX_LIVE_DECODERS}
                  onChange={event => setCompact(event.target.value === "small")}>
                  <option value="auto">Automatic</option>
                  <option value="small">480 px</option>
                </select>
              </label>
              <small>
                {size > MAX_LIVE_DECODERS
                  ? `Showing ${visible.length} tiles · up to ${MAX_LIVE_DECODERS} live decoders active; remaining tiles use light previews.`
                  : "480 px reduces CPU and memory use on slower machines."}
              </small>
            </div>
          </details>
          {pageCount > 1 && <>
            <button type="button" disabled={!currentPage} onClick={() => setPage(currentPage - 1)}>Previous cameras</button>
            <span>{currentPage + 1} / {pageCount}</span>
            <button type="button" disabled={currentPage + 1 === pageCount} onClick={() => setPage(currentPage + 1)}>Next cameras</button>
          </>}
        </>}
      </div>
      <p className="wallHint">
        {playing && timeline.usable
          ? "Pause to select a person in a camera. Pausing playback does not stop indexing."
          : "Recorded archive playback. Pausing playback does not stop indexing."}
      </p>
      <label className="wallSeek">Visible playback range
        <input type="range" aria-label="Archive position" min={0}
          max={Math.ceil((last - timeline.start) / 100)}
          step={1} value={Math.round((time - timeline.start) / 100)}
          aria-valuetext={archiveTime(time, zone)} disabled={!timeline.usable}
          onChange={event => move(timeline.start + 100 * Number(event.target.value))}/>
        {gapSegments.length > 0 && (
          <span className="wallGapStrip" aria-label={gapCount ? `${gapCount} playback gap segment${gapCount === 1 ? "" : "s"}` : "No playback gaps"}>
            {gapSegments.map(seg => (
              <i key={seg.start}
                className={"wallGap-" + seg.state}
                title={`${seg.state === "full" ? "All visible cameras" : seg.state === "partial" ? "Some cameras missing" : "No footage"}: ${archiveTime(seg.start, zone)}–${archiveTime(seg.end, zone)}`}
                style={{ width: `${(seg.end - seg.start) / Math.max(1, timeline.end - timeline.start) * 100}%` }}/>
            ))}
          </span>
        )}
        <span className="line">
          <time>{archiveTime(timeline.start, zone)}</time>
          <small>{gapCount ? `${gapCount} gap interval${gapCount === 1 ? "" : "s"} in view` : "Continuous footage across visible cameras"}</small>
          <time>{archiveTime(timeline.end, zone)}</time>
        </span>
      </label>
      {!timeline.validMinute && <p>This local minute does not occur on the selected day.</p>}
    </section>
    <div className={wallClass}>
      {visible.map((camera, index) => {
        const list = timeline.byCamera.get(camera.id) || [];
        const active = list.filter(clip => clip.from <= time && time < clip.to);
        const playable = active.filter(clip => !clip.issue);
        const clip = playable.length === 1 ? playable[0] : undefined;
        const next = list.find(item => item.from > time && !item.issue);
        const message = playable.length > 1 ? "Overlapping recordings. Open a recording below."
          : active[0]?.issue || (next ? "Next footage at " + archiveTime(next.from, zone)
            : list.length ? "No footage at this time" : "No recording on this day");
        const lightOnly = Boolean(clip && !focused && size > MAX_LIVE_DECODERS && liveDecodersUsed >= MAX_LIVE_DECODERS);
        if (clip && !lightOnly) liveDecodersUsed++;
        return <CameraWallTile
          key={camera.id}
          site={site} zone={zone} camera={camera}
          locationName={camera.location_id ? locationMap.get(camera.location_id) : undefined}
          locations={locations} clip={clip} message={message}
          time={time} playing={playing && workspaceActive && !viewerOpen} speed={speed}
          compact={effectiveCompact} lightOnly={lightOnly}
          focused={Boolean(focused)} size={size} suspendLive={viewerOpen}
          staggerMs={focused || visible.length <= 1 ? 0 : index * 150}
          saveLocation={saveLocation}
          onToggleExpand={() => setFocus(old => old === camera.id ? undefined : camera.id)}
          details={details}/>;
      })}
    </div>
  </div>;
}
