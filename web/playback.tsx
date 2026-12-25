import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Play,
  Pause,
  SkipBack,
  SkipForward,
  Rewind,
  Maximize2,
  Minimize2,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import {
  Boxes,
  PeopleBar,
  usePeople,
  useData,
  type Observation,
} from "./evidence";
import type { Run } from "./src";
import "./playback.css";
import { LockedBar } from "./person-lock";

type Point = [number, number];
type Camera = {
  camera: number;
  name: string;
  width: number;
  height: number;
  period: number;
  timeline: Point[];
};
const seconds = (us: number) => (us / 1e6).toFixed(3) + " s";
function last(c: Camera) {
  return c.timeline.at(-1)![1] + c.period;
}
function index(c: Camera, time: number) {
  let lo = 0,
    hi = c.timeline.length;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (c.timeline[mid][1] <= time) lo = mid + 1;
    else hi = mid;
  }
  return lo - 1;
}
function point(c: Camera, time: number) {
  if (!c.timeline?.length) return;
  const i = index(c, time),
    p = c.timeline[i],
    next = c.timeline[i + 1];
  if (!p || time >= last(c)) return;
  if (
    next &&
    (next[0] !== p[0] + 1 || next[1] - p[1] > 1.6 * c.period) &&
    time >= p[1] + c.period
  )
    return;
  return p;
}

export function Playback({ run, fallback }: { run: Run; fallback: ReactNode }) {
  const feed = useData<Camera[]>(run.id + "/playback");
  const [sampled, switchMode] = useState(false);
  if (!feed.data && !feed.failed)
    return <p role="status">Loading recording timeline…</p>;
  const available = feed.data?.filter((c) => c.timeline?.length);
  if (!available?.length)
    return (
      <>
        <div className="playnote">
          {fallback
            ? "Showing recorded samples."
            : "Continuous video unavailable."}{" "}
          <button onClick={feed.retry}>Check for video</button>
        </div>
        {fallback}
      </>
    );
  return (
    <>
      {fallback && (
        <button className="playnote" onClick={() => switchMode(!sampled)}>
          {sampled ? "Continuous playback" : "View recorded samples"}
        </button>
      )}
      {sampled ? (
        fallback
      ) : (
        <Player
          run={run}
          cameras={feed.data!}
          first={Math.min(...available.map((c) => c.timeline[0][1]))}
          end={Math.max(...available.map(last))}
        />
      )}
    </>
  );
}

type Slice = { key: string; rows: Observation[]; failed?: boolean };
function WindowRows({
  path,
  onData,
}: {
  path: string;
  onData: (s: Slice) => void;
}) {
  const { data, failed } = useData<Observation[]>(path);
  useEffect(() => {
    if (data || failed) onData({ key: path, rows: data ?? [], failed });
  }, [data, failed, path]);
  return null;
}

function Player({
  run,
  cameras,
  first,
  end,
}: {
  run: Run;
  cameras: Camera[];
  first: number;
  end: number;
}) {
  const params = new URLSearchParams(location.search);
  const requested =
    params.get("run") === run.id && params.has("camera")
      ? cameras.find((c) => c.camera === Number(params.get("camera")))
      : undefined;
  const [time, seek] = useState(() => {
    if (!requested) return first;
    const frame = params.has("frame")
      ? requested.timeline?.find((p) => p[0] === Number(params.get("frame")))
      : undefined;
    const at = frame?.[1] ?? Number(params.get("at"));
    return Number.isFinite(at) ? Math.max(first, Math.min(at, end)) : first;
  });
  const [playing, play] = useState(false);
  const [rate, speed] = useState(1);
  const [size, resize] = useState(
    [1, 2, 4, 8].find((n) => n >= cameras.length)!,
  );
  const [page, turn] = useState(0);
  const [focus, expand] = useState<Camera | undefined>(requested);
  const [windows, cache] = useState<Record<number, Slice>>({});
  const [attempt, retry] = useState(0);
  const root = useRef<HTMLElement>(null);
  const pause = () => play(false);
  const visible = focus
    ? [focus]
    : cameras.slice(page * size, (page + 1) * size);
  const base = run.id + "/playback/";
  const entries = visible.map((c) => {
    const p = point(c, time);
    const start = p
      ? Math.max(run.payload.start, Math.floor(p[0] / 32) * 32)
      : 0;
    const limit = p ? Math.min(c.timeline.at(-1)![0] + 1, start + 32) : 0;
    const path = p
      ? base + c.camera + "/overlays?start=" + start + "&end=" + limit
      : "";
    const slice = windows[c.camera];
    return { c, p, path, slice: slice?.key === path ? slice : undefined };
  });
  const model = usePeople(run.id, playing ? undefined : time, pause, {
    data: entries.flatMap(
      ({ slice, p }) => slice?.rows.filter((r) => r.frame === p?.[0]) ?? [],
    ),
    failed: entries.some((e) => e.slice?.failed),
    retry: () => retry((n) => n + 1),
  });
  useEffect(() => {
    if (!playing) return;
    let id = 0,
      previous = performance.now();
    function tick(now: number) {
      if (now - previous >= 24) {
        const delta = Math.round((now - previous) * 1000 * rate);
        previous = now;
        seek((t) => Math.min(end, t + delta));
      }
      id = requestAnimationFrame(tick);
    }
    id = requestAnimationFrame(tick);
    const hide = () => {
      if (document.hidden) play(false);
    };
    document.addEventListener("visibilitychange", hide);
    return () => {
      cancelAnimationFrame(id);
      document.removeEventListener("visibilitychange", hide);
    };
  }, [playing, rate, end]);
  useEffect(() => {
    if (time >= end) play(false);
  }, [time, end]);
  useEffect(() => {
    function escape(e: KeyboardEvent) {
      if (e.key === "Escape") expand(undefined);
    }
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, []);
  function jump(t: number) {
    pause();
    seek(Math.max(first, Math.min(t, end)));
  }
  function step(direction: number) {
    const camera = visible.find((c) => c.timeline?.length);
    if (!camera) return;
    const n =
      index(camera, time - (direction < 0 ? 1 : 0)) + (direction > 0 ? 1 : 0);
    jump(camera.timeline[n]?.[1] ?? (direction > 0 ? end : first));
  }
  const layouts = [1, 2, 4, 8].filter((x) => x / 2 < cameras.length);
  return (
    <section className="playback" ref={root}>
      <LockedBar
        run={run.id}
        now={time / 1e6}
        select={(v) => {
          expand(cameras.find((c) => c.camera === v.camera));
          if (v.start != null) jump(v.start * 1e6);
        }}
      />
      <div className="playtools">
        {focus ? (
          <button onClick={() => expand(undefined)}>Back to grid</button>
        ) : (
          <>
            {layouts.map((n) => (
              <button
                key={n}
                aria-pressed={size === n}
                aria-label={n + " camera layout"}
                onClick={() => {
                  resize(n);
                  turn(0);
                }}
              >
                {n}
              </button>
            ))}
            {size < cameras.length && (
              <>
                <button
                  aria-label="Previous cameras"
                  disabled={!page}
                  onClick={() => turn(page - 1)}
                >
                  <ChevronLeft />
                </button>
                <button
                  aria-label="Next cameras"
                  disabled={(page + 1) * size >= cameras.length}
                  onClick={() => turn(page + 1)}
                >
                  <ChevronRight />
                </button>
              </>
            )}
          </>
        )}
        <strong>
          {seconds(time - first)} / {seconds(end - first)}
        </strong>
        <button
          aria-label="Full screen"
          onClick={() =>
            document.fullscreenElement
              ? document.exitFullscreen()
              : root.current?.requestFullscreen()
          }
        >
          <Maximize2 />
        </button>
      </div>
      <div className={"feeds layout" + (focus ? 1 : size)}>
        {entries.map(({ c, p, path }) => (
          <div key={c.camera}>
            {model.enabled && path && (
              <WindowRows
                key={attempt}
                path={path}
                onData={(s) => cache((old) => ({ ...old, [c.camera]: s }))}
              />
            )}
            <Stream
              c={c}
              url={"/v1/runs/" + base + c.camera + "/video"}
              time={time}
              p={p}
              rate={rate}
              playing={playing}
              model={model}
              focused={!!focus}
              toggle={() => expand(focus ? undefined : c)}
            />
          </div>
        ))}
      </div>
      <div className="playtools">
        <button
          aria-label="Rewind 10 seconds"
          onClick={() => jump(time - 10000000)}
        >
          <Rewind />
        </button>
        <button aria-label="Previous frame" onClick={() => step(-1)}>
          <SkipBack />
        </button>
        <button
          className="solid"
          aria-label={playing ? "Pause" : "Play"}
          onClick={() => {
            if (time >= end) seek(first);
            play(!playing);
          }}
        >
          {playing ? <Pause /> : <Play />}
        </button>
        <button aria-label="Next frame" onClick={() => step(1)}>
          <SkipForward />
        </button>
        <input
          type="range"
          aria-label="Session timeline"
          min={first}
          max={end}
          step={1}
          value={time}
          onChange={(e) => jump(+e.target.value)}
        />
        <select
          aria-label="Playback speed"
          value={rate}
          onChange={(e) => speed(+e.target.value)}
        >
          {[0.25, 0.5, 1, 1.5, 2].map((n) => (
            <option key={n} value={n}>
              {n}×
            </option>
          ))}
        </select>
      </div>
      <PeopleBar model={model} cameras={visible.map((c) => c.camera)} />
      {model.panel}
    </section>
  );
}

function Stream({
  c,
  time,
  p,
  playing,
  rate,
  url,
  model,
  focused,
  toggle,
}: {
  c: Camera;
  time: number;
  p?: Point;
  playing: boolean;
  rate: number;
  url: string;
  model: ReturnType<typeof usePeople>;
  focused: boolean;
  toggle: () => void;
}) {
  const ref = useRef<HTMLVideoElement>(null);
  const [error, fail] = useState(false);
  const [ready, loaded] = useState(false);
  const [seeking, wait] = useState(false);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const video = ref.current;
    if (!video || !ready) return;
    if (!p) {
      video.pause();
      return;
    }
    const target = (time - c.timeline[0][1]) / 1e6;
    const drift = target - video.currentTime;
    if (!playing) video.pause();
    if (
      (!playing && Math.abs(drift) > 0.00001) ||
      (playing &&
        !video.seeking &&
        Math.abs(drift) > Math.max(0.055, c.period / 1e6))
    ) {
      video.currentTime = target;
    }
    video.playbackRate = rate;
    if (playing && video.paused && !video.ended)
      void video.play().catch((e) => {
        if (e.name !== "AbortError") fail(true);
      });
  }, [time, playing, rate, ready, c, p]);
  const missing = !c.timeline?.length || error;
  return (
    <article className="feed">
      {!missing && (
        <div
          className="imagePlane"
          style={{
            aspectRatio: String(c.width / c.height),
            width: "min(100cqw, " + (100 * c.width) / c.height + "cqh)",
            visibility: p ? "visible" : "hidden",
          }}
        >
          <video
            ref={ref}
            key={attempt}
            muted
            playsInline
            preload="auto"
            src={url}
            onLoadedMetadata={() => loaded(true)}
            onError={() => fail(true)}
            onSeeking={() => wait(true)}
            onSeeked={() => wait(false)}
          />
          {p && ready && !seeking && <Boxes cam={c.camera} model={model} />}
        </div>
      )}
      {(missing || !p) && (
        <div className="lost">
          {missing
            ? "Video unavailable"
            : time < c.timeline[0][1]
              ? "Not started"
              : time >= last(c)
                ? "Recording ended"
                : "Recording gap"}
          {error && (
            <button
              onClick={() => {
                loaded(false);
                fail(false);
                retry((n) => n + 1);
              }}
            >
              Retry video
            </button>
          )}
        </div>
      )}
      <div className="caption">
        <b>{c.name}</b>
        {p && !missing && (
          <span>
            Frame {p[0]} · {seconds(p[1])}
          </span>
        )}
      </div>
      <button
        className="expand"
        aria-label={(focused ? "Restore " : "Expand ") + c.name}
        onClick={toggle}
      >
        {focused ? <Minimize2 /> : <Maximize2 />}
      </button>
    </article>
  );
}
