import { useEffect, useState } from "react";
import { readStorage } from "./browser-storage";
import { useData } from "./evidence";
import { RecordingPicker } from "./recording-picker";
import { runs } from "./recordings";
import { useLock, useRecording } from "./person-lock";
import { PersonMap, type Layout } from "./person-map";
import type { Run } from "./src";
import "./camera-graph.css";
import { MapEditor } from "./map-editor";

export type Route = {
  source: number;
  target: number;
  adjacent: boolean;
  overlap: boolean;
  seconds?: number[] | null;
  transitions?: number;
  simultaneous?: number;
  uncertainty?: string;
  entry?: Record<string, number>;
  exit?: Record<string, number>;
  gap_m?: number;
  shared?: number;
};
type Graph = {
  graph: {
    id: string;
    version?: string;
    config: { version?: string };
    state?: string;
    purpose?: string;
    source?: { run: string };
    eligible_tracks?: number;
    weak?: Pick<Route, "source" | "target" | "transitions" | "simultaneous">[];
  };
  nodes: { id: number }[];
  edges: Route[];
};
const label = (id: number) => "Camera " + String(id).padStart(2, "0");
const zones = (items?: Record<string, number>) =>
  Object.entries(items ?? {})
    .map(([zone, n]) => zone + " (" + n + ")")
    .join(", ") || "Unavailable";
const range = (r: Route) =>
  r.seconds
    ? r.seconds[0].toFixed(2) + "–" + r.seconds[2].toFixed(2) + " s"
    : "No travel estimate";
const key = (r: Route) => r.source + "-" + r.target;

export function CameraGraph({ requested }: { requested: string | null }) {
  const [list, set] = useState<Run[]>();
  const [failed, fail] = useState(false);
  useEffect(() => {
    runs()
      .then((jobs) => set(jobs.filter((j) => j.status === "completed")))
      .catch(() => fail(true));
  }, []);
  const current =
    list?.find(
      (j) => j.id === (requested || readStorage("local", "scout.run")),
    ) ??
    list?.find((j) => j.payload.mode === "saved") ??
    list?.[0];
  useRecording(current?.id);
  const locked = useLock(current?.id);
  const layouts = useData<Layout[]>(locked ? locked.run + "/maps" : "");
  const [opened, open] = useState(false);
  if (failed)
    return (
      <button onClick={() => location.reload()}>
        Could not load recordings · Retry
      </button>
    );
  if (!list) return <p>Loading recordings…</p>;
  if (!current)
    return <p>Process a recording to see its camera connections.</p>;
  return (
    <section className="pv-stack topology">
      <div className="pv-row">
        <RecordingPicker
          run={current}
          list={list}
          choose={(id) => location.assign("/map?run=" + id)}
        />
        <a className="pv-secondary" href={"/?run=" + current.id}>
          Open recording
        </a>
      </div>
      {requested && current.id !== requested && (
        <p role="status">
          Requested recording unavailable. Showing the selected completed
          recording.
        </p>
      )}
      {locked ? (
        <>
          <PersonMap
            key={current.id + locked.identity}
            run={current}
            identity={locked.identity}
            layouts={layouts.data ?? []}
          />
          {layouts.failed && (
            <button onClick={layouts.retry}>
              Floor plans unavailable · Retry
            </button>
          )}
          <details
            onToggle={(e) => {
              if (e.currentTarget.open) open(true);
            }}
          >
            <summary>General camera graph and map editor</summary>
            {opened && (
              <Connections
                key={current.id}
                run={current}
                onSaved={layouts.retry}
              />
            )}
          </details>
        </>
      ) : (
        <Connections key={current.id} run={current} />
      )}
    </section>
  );
}

function Connections({ run, onSaved }: { run: Run; onSaved?: () => void }) {
  const graph = useData<Graph>(run.id + "/topology");
  const cameras = useData<{ camera: number; name: string }[]>(
    run.id + "/playback",
  );
  const [focused, focus] = useState<string>();
  const [editing, setEditing] = useState(false);
  if (graph.failed)
    return (
      <button onClick={graph.retry}>Camera graph unavailable · Retry</button>
    );
  if (!graph.data) return <p>Loading camera connections…</p>;
  const { graph: meta, edges } = graph.data;
  const version = meta.version ?? meta.config.version;
  const estimated = version === "estimated-video-v1";
  const calibrated =
    version === "scout-geometry-v1" || version === "calibrated-video-v1";
  const names = new Map(cameras.data?.map((c) => [c.camera, c.name]));
  const name = (id: number) => names.get(id) ?? label(id);
  const ids = run.payload.sources.map((s) => s.camera).sort((a, b) => a - b);
  const routes = edges.filter(
    (e) =>
      ids.includes(e.source) &&
      ids.includes(e.target) &&
      (e.adjacent || e.overlap),
  );
  const active = routes.find((e) => key(e) === focused) ?? routes[0];
  const nodes = ids.map((id, i) => {
    const angle = (i / ids.length) * 2 * Math.PI - Math.PI / 2;
    return {
      id,
      x: 270 + (ids.length === 1 ? 0 : Math.cos(angle) * 197),
      y: 195 + (ids.length === 1 ? 0 : Math.sin(angle) * 145),
    };
  });
  const title = estimated
    ? "Estimated connectivity"
    : calibrated
      ? "Calibrated connectivity"
      : version === "manual-video-v1"
        ? "Manual connections"
        : "Unknown connectivity";
  const summary = (r: Route) =>
    name(r.source) +
    " → " +
    name(r.target) +
    " · " +
    range(r) +
    (r.transitions != null
      ? " · " +
        r.transitions +
        " transitions · " +
        r.simultaneous +
        " simultaneous · " +
        r.uncertainty +
        " uncertainty"
      : "") +
    (r.overlap ? " · Overlapping views" : "");
  return (
    <>
      <div className="pv-row">
        <button className="pv-secondary" onClick={() => setEditing(!editing)}>
          {editing ? "Back to original graph" : "Edit map & revisions"}
        </button>
      </div>
      {editing ? (
        <MapEditor
          run={run.id}
          cameras={ids}
          name={name}
          edges={edges}
          onSaved={onSaved}
        />
      ) : (
        <div className="graphLayout">
          <section className="pv-panel">
            <h2>{title}</h2>
            <p>
              {ids.length} cameras · {routes.length} directed links. Schematic
              positions do not represent a floor plan.
            </p>
            {estimated && (
              <p>
                {meta.eligible_tracks} eligible tracks ·{" "}
                {meta.purpose === "development"
                  ? "Separate development priors"
                  : "Estimated from this recording for exploratory review"}
              </p>
            )}
            {!routes.length && (
              <p role="status">
                {ids.length === 1
                  ? "Single camera. No cross-camera route is possible."
                  : estimated
                    ? "Insufficient evidence. Each direction needs three independent transitions or three synchronized matches."
                    : "No supported links in this graph version."}{" "}
                Appearance search remains available.
              </p>
            )}
            <svg
              className="networkView"
              viewBox="0 0 540 390"
              aria-label="Directed camera connections"
            >
              <defs>
                {["#74918e", "#0f766e"].map((fill, i) => (
                  <marker
                    key={i}
                    id={"arrow" + i}
                    orient="auto"
                    markerWidth="7"
                    markerHeight="7"
                    refX="6"
                    refY="3.5"
                    viewBox="0 0 7 7"
                  >
                    <path d="M0 0L7 3.5L0 7Z" fill={fill} />
                  </marker>
                ))}
              </defs>
              {[...routes]
                .sort((a, b) => Number(a === active) - Number(b === active))
                .map((r) => {
                  const a = nodes.find((n) => n.id === r.source)!,
                    b = nodes.find((n) => n.id === r.target)!;
                  const angle = Math.atan2(b.y - a.y, b.x - a.x),
                    dx = Math.cos(angle),
                    dy = Math.sin(angle);
                  const path =
                    "M" +
                    (a.x + dx * 32 - dy * 8) +
                    " " +
                    (a.y + dy * 32 + dx * 8) +
                    " L" +
                    (b.x - dx * 35 - dy * 8) +
                    " " +
                    (b.y - dy * 35 + dx * 8);
                  const choose = () => focus(key(r));
                  return (
                    <g
                      key={key(r)}
                      onMouseEnter={choose}
                      onClick={choose}
                      style={{ cursor: "pointer" }}
                    >
                      <title>{summary(r)}</title>
                      <path d={path} stroke="transparent" strokeWidth="14" />
                      <path
                        d={path}
                        stroke={r === active ? "#0f766e" : "#74918e"}
                        opacity={r === active ? 1 : 0.5}
                        strokeWidth={r === active ? 3 : 1.5}
                        strokeDasharray={r.overlap ? "6 4" : undefined}
                        markerEnd={
                          r === active ? "url(#arrow1)" : "url(#arrow0)"
                        }
                      />
                    </g>
                  );
                })}
              {nodes.map((n) => (
                <g key={n.id}>
                  <title>{name(n.id)}</title>
                  <circle
                    cx={n.x}
                    cy={n.y}
                    r="30"
                    fill={
                      active &&
                      (active.source === n.id || active.target === n.id)
                        ? "#ccfbf1"
                        : "white"
                    }
                    stroke="#0f766e"
                    strokeWidth="2"
                  />
                  <text
                    x={n.x}
                    y={n.y + 6}
                    textAnchor="middle"
                    fontSize="19"
                    fontWeight="700"
                  >
                    {String(n.id).padStart(2, "0")}
                  </text>
                </g>
              ))}
            </svg>
            <small>
              Arrows show direction. Dashed lines indicate overlapping
              visibility. Select a link to inspect its evidence.
            </small>
            <div className="nodeNames">
              {ids.map((id) => (
                <span key={id}>
                  {String(id).padStart(2, "0")} · {name(id)}
                  {!routes.some((r) => r.source === id || r.target === id)
                    ? " · No supported link"
                    : ""}
                </span>
              ))}
            </div>
          </section>
          <aside className="pv-panel">
            <h2>Route evidence</h2>
            {active ? (
              <div className="routeEvidence" aria-live="polite">
                <strong>
                  {name(active.source)} → {name(active.target)}
                </strong>
                <p>
                  {active.overlap ? "Overlapping views" : "Directed transition"}
                </p>
                <p>
                  {range(active)}
                  {active.seconds
                    ? " · Median " + active.seconds[1].toFixed(2) + " s"
                    : ""}
                </p>
                {estimated && (
                  <>
                    <p>
                      {active.transitions} transitions · {active.simultaneous}{" "}
                      synchronized matches
                    </p>
                    <p>Uncertainty · {active.uncertainty}</p>
                    <p>Exit zones · {zones(active.exit)}</p>
                    <p>Entry zones · {zones(active.entry)}</p>
                    <small>
                      Times show the 5th to 95th percentiles of observed gaps.
                      Zones describe the image, not physical coordinates.
                    </small>
                  </>
                )}
                {calibrated && (
                  <p>
                    Calibrated gap · {active.gap_m?.toFixed(2)} m
                    {active.shared != null
                      ? " · " + active.shared + " shared cells"
                      : ""}
                  </p>
                )}
                {!estimated && (
                  <small>
                    Timing comes from{" "}
                    {calibrated ? "calibration" : "manual settings"}.
                    Observation counts are unavailable.
                  </small>
                )}
              </div>
            ) : (
              <p>No supported route to inspect.</p>
            )}
            <div className="routeChoices">
              {routes.map((r) => (
                <button
                  key={key(r)}
                  aria-pressed={active === r}
                  onFocus={() => focus(key(r))}
                  onClick={() => focus(key(r))}
                  onMouseEnter={() => focus(key(r))}
                >
                  {summary(r)}
                </button>
              ))}
            </div>
            {!!meta.weak?.length && (
              <details>
                <summary>Insufficient support ({meta.weak.length})</summary>
                {meta.weak.map((r) => (
                  <p key={r.source + "-" + r.target}>
                    {name(r.source)} → {name(r.target)} · {r.transitions}{" "}
                    transitions · {r.simultaneous} synchronized
                  </p>
                ))}
              </details>
            )}
            <details>
              <summary>Graph version</summary>
              <small>
                {version} · {meta.id}
              </small>
              <p>Recording {run.id}</p>
              {meta.source && <p>Evidence run {meta.source.run}</p>}
            </details>
          </aside>
        </div>
      )}
    </>
  );
}
