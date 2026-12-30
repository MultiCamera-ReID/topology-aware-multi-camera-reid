import { AccessGate } from "./access";
import { readStorage, writeStorage } from "./browser-storage";
import { RecordingPicker } from "./recording-picker";
import { get, runs } from "./recordings";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { Navigation, Preview, previewPage } from "./preview";
import { Sessions } from "./sessions";
import { Archive, archivePage } from "./archive";
import {
  ChevronLeft,
  ChevronRight,
  Maximize2,
  Pause,
  Play,
  SkipBack,
  SkipForward,
  X,
  RefreshCw,
  CloudOff,
  VideoOff,
  UploadCloud,
  CircleCheck,
  LoaderCircle,
  Square,
  Columns2,
  Grid2X2,
  Grid3X3,
  Clock3,
  Film,
  Search,
} from "lucide-react";
import "@fontsource-variable/inter";
import "./style.css";
import { Boxes, PeopleBar, usePeople } from "./evidence";

import { Processing } from "./processing";
import { Playback } from "./playback";
import { LockedBar, useRecording } from "./person-lock";
import { Release } from "./release";
type Source = { camera: number; file: string | null };
export type Run = {
  model_id: string | null;
  graph_id: string | null;
  attempt: number;
  id: string;
  status: "pending" | "running" | "completed" | "failed";
  error: string | null;
  checkpoint: Record<string, number>;
  payload: {
    mode: "saved" | "scout" | "video";
    sources: (Source & { sha256?: string })[];
    start: number;
    end: number;
    parent_id?: string;
  };
};
type Point = { frame: number; times: Record<string, number | null> };
const params = new URLSearchParams(location.search);
const layouts = [1, 2, 4, 8];
const icons = [Square, Columns2, Grid2X2, Grid3X3];
const review = import.meta.env.DEV ? "http://127.0.0.1:8577/" : "/review";

function time(us: number | null | undefined) {
  if (us == null) return "Time unavailable";
  const ms = Math.round(us / 1000);
  return (
    [
      Math.floor(ms / 3600000),
      Math.floor(ms / 60000) % 60,
      Math.floor(ms / 1000) % 60,
    ]
      .map((n) => String(n).padStart(2, "0"))
      .join(":") +
    "." +
    String(ms % 1000).padStart(3, "0")
  );
}
function Notice({
  icon,
  title,
  children,
}: {
  icon: ReactNode;
  title: string;
  children?: ReactNode;
}) {
  return (
    <section className="notice" role="status">
      <div>{icon}</div>
      <h2>{title}</h2>
      {children}
    </section>
  );
}
function Recovery({ retry, title }: { retry: () => void; title: string }) {
  return (
    <Notice icon={<CloudOff />} title={title}>
      <p>Check the local API and recording cache, then try again.</p>
      <div className="flex flex-wrap gap-3 justify-center">
        <button className="solid" onClick={retry}>
          <RefreshCw />
          Retry
        </button>
      </div>
    </Notice>
  );
}
function Tile({
  model,
  source,
  point,
  id,
  expand,
}: {
  model: ReturnType<typeof usePeople>;
  source: Source;
  point: Point;
  id: string;
  expand?: () => void;
}) {
  const c = source.camera;
  const [broken, setBroken] = useState("");
  const [loaded, setLoaded] = useState("");
  const [attempt, setAttempt] = useState(0);
  const url =
    "/v1/runs/" +
    id +
    "/previews/" +
    point.frame +
    "/" +
    c +
    "?retry=" +
    attempt;
  const label = source.file || "Camera " + String(c).padStart(2, "0");
  return (
    <article className="feed">
      {broken === url || !(c in point.times) ? (
        <div className="lost">
          <VideoOff />
          Missing frame {point.frame}
          {broken === url && (
            <button onClick={() => setAttempt(attempt + 1)}>Retry frame</button>
          )}
        </div>
      ) : (
        <div className="imagePlane">
          <img
            key={url}
            src={url}
            onLoad={() => setLoaded(url)}
            alt={label + " at frame " + point.frame}
            onError={() => setBroken(url)}
          />
          {loaded === url && <Boxes model={model} cam={c} />}
        </div>
      )}
      <div className="caption">
        <b>{label}</b>
        <span>{time(point.times[c])}</span>
      </div>
      {expand && (
        <button
          className="expand"
          onClick={expand}
          aria-label={"Expand " + label}
        >
          <Maximize2 />
        </button>
      )}
    </article>
  );
}
function nearestSample(points: Point[], camera: number, us: number) {
  return points.reduce((best, p, i) => {
    const delta = (point: Point) =>
      point.times[camera] == null
        ? Infinity
        : Math.abs(point.times[camera]! - us);
    return delta(p) < delta(points[best]) ? i : best;
  }, 0);
}
function Board({ run }: { run: Run }) {
  const [params] = useState(() => new URLSearchParams(location.search));
  const { sources, mode } = run.payload;
  const [points, setPoints] = useState<Point[]>();
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const [index, setIndex] = useState(0);
  const [playing, play] = useState(false);
  const [size, resize] = useState(
    layouts.includes(Number(params.get("layout")))
      ? Number(params.get("layout"))
      : 4,
  );
  const [page, go] = useState(0);
  const [focus, setFocus] = useState<Source>();
  const dialog = useRef<HTMLDialogElement>(null);
  const pages = Math.ceil(sources.length / size);
  const point = points?.[index];
  const model = usePeople(run.id, point?.frame, () => play(false));
  const visible = sources.slice(page * size, (page + 1) * size);
  useEffect(() => {
    let current = true;
    setError(false);
    get<Point>("runs/" + run.id + "/previews")
      .then((data) => {
        if (!current) return;
        const desired =
          params.get("run") === run.id
            ? Number(params.get("frame") || 8400)
            : 8400;
        const cam =
          params.get("run") === run.id && params.has("camera")
            ? sources.findIndex(
                (s) => s.camera === Number(params.get("camera")),
              )
            : -1;
        setIndex(
          cam >= 0 && !params.has("frame") && params.has("at")
            ? nearestSample(data, sources[cam].camera, Number(params.get("at")))
            : Math.max(
                0,
                data.findIndex((p) => p.frame === desired),
              ),
        );
        if (params.get("run") === run.id)
          go(
            cam >= 0
              ? Math.floor(cam / size)
              : Math.min(
                  pages - 1,
                  Math.max(0, Math.floor(Number(params.get("page")) || 0)),
                ),
          );
        setPoints(data);
      })
      .catch(() => {
        if (current) setError(true);
      });
    return () => {
      current = false;
    };
  }, [run.id, retry]);
  useEffect(() => {
    if (!point) return;
    const query = new URLSearchParams({
      run: run.id,
      layout: String(size),
      page: String(page),
      frame: String(point.frame),
    });
    history.replaceState(null, "", "?" + query);
  }, [run.id, point, size, page]);
  useEffect(() => {
    if (!playing || !points) return;
    const timer = setInterval(
      () => setIndex((i) => (i + 1) % points.length),
      800,
    );
    return () => clearInterval(timer);
  }, [playing, points]);
  function seek(n: number) {
    play(false);
    setIndex(n);
  }
  if (error)
    return (
      <Recovery
        title="Previews unavailable"
        retry={() => setRetry(retry + 1)}
      />
    );
  if (!points)
    return (
      <Notice
        icon={<LoaderCircle className="animate-spin" />}
        title="Loading previews"
      />
    );
  if (!point)
    return (
      <Notice icon={<VideoOff />} title="No sampled frames">
        <p>
          {mode === "video"
            ? "Uploaded video sessions have no SCOUT frame cache."
            : "This interval has no cached previews."}
        </p>
        <a className="solid" href={"/search?run=" + run.id}>
          Inspect recorded tracks
        </a>
      </Notice>
    );
  const controls = (
    <div className="transport flex items-center gap-3">
      <div className="flex gap-1 items-center">
        <button
          title="Previous sample"
          disabled={!index}
          onClick={() => seek(index - 1)}
        >
          <SkipBack />
        </button>
        <button
          className="play"
          aria-label={playing ? "Pause" : "Play"}
          onClick={() => play(!playing)}
        >
          {playing ? <Pause /> : <Play />}
        </button>
        <button
          title="Next sample"
          disabled={index === points.length - 1}
          onClick={() => seek(index + 1)}
        >
          <SkipForward />
        </button>
      </div>
      <input
        aria-label="Sample timeline"
        type="range"
        min="0"
        max={points.length - 1}
        value={index}
        onChange={(e) => seek(Number(e.target.value))}
      />
      <strong>Frame {point.frame}</strong>
      <span className="samples">
        {index + 1} / {points.length}
      </span>
    </div>
  );
  return (
    <>
      <div className="toolbar flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-3 items-center">
          <span className="record">
            <Film />
            Sampled replay
          </span>
          <span className="hint">Sequence 1 · Elapsed time</span>
        </div>
        <div className="flex items-center gap-3">
          {pages > 1 && (
            <div className="pager flex items-center">
              <button
                aria-label="Previous cameras"
                disabled={!page}
                onClick={() => go(page - 1)}
              >
                <ChevronLeft />
              </button>
              {page + 1} / {pages}
              <button
                aria-label="Next cameras"
                disabled={page === pages - 1}
                onClick={() => go(page + 1)}
              >
                <ChevronRight />
              </button>
            </div>
          )}
          <div className="layouts flex" role="group" aria-label="Grid layout">
            {layouts.map((n, i) => {
              const Icon = icons[i];
              return (
                <button
                  key={n}
                  aria-label={n + " camera layout"}
                  aria-pressed={n === size}
                  onClick={() => {
                    resize(n);
                    go(0);
                  }}
                >
                  <Icon />
                  {n}
                </button>
              );
            })}
          </div>
        </div>
      </div>
      <LockedBar
        run={run.id}
        now={Object.values(point.times).find((t) => t != null)! / 1e6}
        select={(v) => {
          const i = sources.findIndex((s) => s.camera === v.camera);
          if (i >= 0) go(Math.floor(i / size));
          if (v.start != null)
            seek(nearestSample(points, v.camera, v.start * 1e6));
        }}
      />
      <section aria-label="Camera grid" className={"feeds layout" + size}>
        {visible.map((source) => (
          <Tile
            model={model}
            key={source.camera}
            source={source}
            point={point}
            id={run.id}
            expand={() => {
              setFocus(source);
              dialog.current?.showModal();
            }}
          />
        ))}
      </section>
      {!focus && controls}
      {!focus && (
        <PeopleBar model={model} cameras={visible.map((s) => s.camera)} />
      )}
      <dialog
        ref={dialog}
        aria-label="Full screen camera"
        onClose={() => setFocus(undefined)}
      >
        <button
          className="close"
          aria-label="Close full screen"
          onClick={() => dialog.current?.close()}
        >
          <X />
        </button>
        {focus && (
          <>
            <Tile model={model} source={focus} point={point} id={run.id} />
            {controls}
            <PeopleBar model={model} cameras={[focus.camera]} />
          </>
        )}
      </dialog>
      {model.panel}
      <p className="foot">
        <Clock3 />
        Shared frame index · Camera timestamps may differ. Playback advances one
        cached sample every 0.8 seconds.
      </p>
    </>
  );
}
function App() {
  const [params] = useState(() => new URLSearchParams(location.search));
  const [list, setList] = useState<Run[]>();
  const [error, setError] = useState(false);
  const [attempt, retry] = useState(0);
  const [id, select] = useState(
    params.get("run") || readStorage("local", "scout.run") || "",
  );
  const run =
    list?.find((r) => r.id === id) ??
    list?.find((r) => r.payload.mode === "saved" && r.status === "completed") ??
    list?.[0];
  const busy = run?.status === "running" || run?.status === "pending";
  useRecording(run?.id);
  useEffect(() => {
    let current = true;
    setError(false);
    runs()
      .then((data) => {
        if (current) setList(data);
      })
      .catch(() => {
        if (current) setError(true);
      });
    return () => {
      current = false;
    };
  }, [attempt]);
  useEffect(() => {
    if (!busy || error) return;
    const timer = setTimeout(() => retry((x) => x + 1), 5000);
    return () => clearTimeout(timer);
  }, [list, busy, error]);
  useEffect(() => {
    if (run) {
      writeStorage("local", "scout.run", run.id);
      if (new URLSearchParams(location.search).get("run") !== run.id)
        history.replaceState(null, "", "?run=" + run.id);
    }
  }, [run?.id]);
  const link = review + "?run=" + (run?.id || "");
  return (
    <>
      <Navigation review={link} />
      <main className="wrap">
        <div className="heading flex items-center justify-between flex-wrap gap-4">
          <div>
            <h1>Cameras</h1>
            {run && !error && (
              <div className="summary flex gap-3 items-center">
                <span>{run.payload.sources.length} cameras</span>
                <span className={run.status === "completed" ? "complete" : ""}>
                  {run.status === "completed" && <CircleCheck />}
                  {run.status}
                </span>
              </div>
            )}
          </div>
          {run && !error && (
            <div className="flex flex-wrap gap-3">
              <a className="solid" href="/investigate">
                <Search />
                Search archive
              </a>
              <a className="solid" href="/sessions">
                <UploadCloud />
                Upload videos
              </a>
              <RecordingPicker list={list ?? []} run={run} choose={select} />
              <a href="/registry">Camera registry</a>
            </div>
          )}
        </div>
        {error ? (
          <Recovery
            title="Cannot reach the camera service"
            retry={() => retry(attempt + 1)}
          />
        ) : !list ? (
          <Notice
            title="Loading recordings"
            icon={<LoaderCircle className="animate-spin" />}
          />
        ) : !run ? (
          <Notice icon={<UploadCloud />} title="Add your camera footage">
            <p>Search a configured camera archive, or use the legacy upload workflow.</p>
            <a className="solid" href="/investigate">
              <Search />
              Search archive
            </a>
            <a className="solid" href="/sessions">
              <UploadCloud />
              Upload videos
            </a>
            <a href="/registry">Camera registry</a>
            <button onClick={() => retry(attempt + 1)}>
              <RefreshCw />
              Check for recordings
            </button>
          </Notice>
        ) : run.status === "completed" ? (
          <Playback
            key={run.id}
            run={run}
            fallback={run.payload.mode !== "video" ? <Board run={run} /> : null}
          />
        ) : run.payload.sources[0]?.sha256 && !run.payload.parent_id ? (
          <Processing
            key={run.id}
            run={run}
            refresh={() => retry((x) => x + 1)}
          />
        ) : (
          <Notice
            icon={
              busy ? <LoaderCircle className="animate-spin" /> : <VideoOff />
            }
            title={busy ? "Preparing recording" : "Processing failed"}
          >
            <p>
              {Object.keys(run.checkpoint).length} of 3 stages saved.{" "}
              {run.error}
            </p>
          </Notice>
        )}
        {run?.status === "completed" &&
          !error &&
          (run.payload.sources[0]?.sha256 && !run.payload.parent_id ? (
            <Processing
              key={run.id}
              run={run}
              refresh={() => retry((x) => x + 1)}
            />
          ) : (
            run.payload.mode === "video" && (
              <a className="solid" href={"/search?run=" + run.id}>
                Inspect recorded tracks
              </a>
            )
          ))}
      </main>
    </>
  );
}
// A camera seek from search keeps the gallery mounted, including its transient
// query scores. Browser Back restores the story without serializing any image.
function ReviewRoute() {
  const [camera, setCamera] = useState(false);
  useEffect(() => {
    const change = () => setCamera(location.pathname === "/");
    window.addEventListener("popstate", change);
    return () => window.removeEventListener("popstate", change);
  }, []);
  return (
    <>
      <div
        hidden={camera}
        onClick={(e) => {
          if (
            e.defaultPrevented ||
            e.button ||
            e.ctrlKey ||
            e.metaKey ||
            e.shiftKey ||
            e.altKey
          )
            return;
          const link = (e.target as Element).closest<HTMLAnchorElement>(
            "a[data-seek]",
          );
          if (!link || location.pathname !== "/search") return;
          e.preventDefault();
          history.pushState(null, "", link.href);
          window.dispatchEvent(new PopStateEvent("popstate"));
          window.scrollTo(0, 0);
        }}
      >
        <Preview
          review={
            review + "?run=" + encodeURIComponent(params.get("run") || "")
          }
        />
      </div>
      {camera && <App />}
    </>
  );
}
function Application() {
  return archivePage ? (
    <Archive />
  ) : location.pathname === "/release" ? (
    <Release />
  ) : location.pathname === "/sessions" ? (
    <Sessions leave={() => location.assign("/")} />
  ) : previewPage ? (
    <ReviewRoute />
  ) : (
    <App />
  );
}
createRoot(document.getElementById("root")!).render(<AccessGate><Application /></AccessGate>);
