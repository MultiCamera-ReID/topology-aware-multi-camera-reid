import { useCallback, useEffect, useState } from "react";
import { useData, type Journey, type Visit } from "./evidence";
import type { Run } from "./src";
import type { Camera } from "./story";
import type { Route } from "./camera-graph";
import { LockedBar, VisitStrip, cameraUrl } from "./person-lock";
import { JourneyClip } from "./journey-clip";
import "./person-map.css";
import { JourneyExport } from "./journey-export";

export type Layout = {
  id: string;
  plan: string | null;
  positions: Record<number, [number, number]>;
};
type Graph = {
  graph: { id: string; version?: string; config?: { version?: string } };
  edges: Route[];
};
const stamp = (s: number | null) =>
  s == null ? "Time unknown" : s.toFixed(3) + " s";
const range = (v: Visit) => stamp(v.start) + " – " + stamp(v.end);
const label = (i: number) => String(i).padStart(2, "0");

function transitions(history: Journey, edges: Route[]) {
  const visits = history.timeline;
  let covered = visits[0]?.end;
  return visits.slice(1).map((to, i) => {
    const from = visits[i];
    const gap =
      from.end == null || to.start == null ? null : to.start - from.end;
    const missing =
      covered == null || to.start == null
        ? null
        : Math.max(0, to.start - covered);
    if (to.end != null) covered = Math.max(covered ?? to.end, to.end);
    const edge = edges.find(
      (e) => e.source === from.camera && e.target === to.camera,
    );
    // A membership tree need not link chronological neighbours directly.
    const link = history.links?.find(
      (l) =>
        (l.a === from.key && l.b === to.key) ||
        (l.b === from.key && l.a === to.key),
    );
    const decision = link?.variants.combined;
    const uncertain =
      !decision ||
      decision[2] !== "accepted" ||
      gap == null ||
      !edge ||
      edge.uncertainty === "high" ||
      (gap < 0 && !edge.overlap) ||
      decision[1].startsWith("unknown");
    return {
      from,
      to,
      gap,
      missing,
      edge,
      decision,
      uncertain,
      cosine: link?.cosine,
      i,
    };
  });
}
export type Transition = ReturnType<typeof transitions>[number];
function Connection({ item: t }: { item: Transition }) {
  const bounds = t.edge?.seconds;
  return (
    <div className={"journeyEvidence" + (t.uncertain ? " uncertain" : "")}>
      <strong>
        Visit {t.i + 1} → {t.i + 2} ·{" "}
        {t.uncertain ? "Uncertain transition" : "Inferred connection"}
      </strong>
      <p>
        {t.gap == null
          ? "Observed gap unavailable"
          : t.gap < 0
            ? "Visit intervals overlap by " + stamp(-t.gap)
            : "Observed gap " + stamp(t.gap)}
        {t.missing != null &&
          t.missing > 0 &&
          " · Missing coverage " + stamp(t.missing)}
      </p>
      <p>
        Expected travel{" "}
        {bounds ? stamp(bounds[0]) + " – " + stamp(bounds[2]) : "unavailable"}
        {t.edge?.overlap ? " · Overlapping camera views" : ""}
      </p>
      <p>
        {t.decision
          ? "Association score " +
            (t.decision[0]?.toFixed(3) ?? "unavailable") +
            " · " +
            t.decision[1].replaceAll("_", " ")
          : "No direct association between these visits."}
        {t.cosine != null && " · Cosine " + t.cosine.toFixed(3)}
      </p>
      <small>
        Association confidence unavailable.{" "}
        {t.edge?.uncertainty && "Route uncertainty " + t.edge.uncertainty + "."}
      </small>
    </div>
  );
}

export function PersonMap({
  run,
  identity,
  layouts,
}: {
  run: Run;
  identity: string;
  layouts: Layout[];
}) {
  const history = useData<Journey>(
    run.id + "/identities/" + encodeURIComponent(identity),
  );
  const feed = useData<Camera[]>(run.id + "/playback");
  const graph = useData<Graph>(run.id + "/topology");
  return (
    <section className="pv-panel personMap">
      <LockedBar run={run.id} onMap />
      <h2>Recorded camera visits</h2>
      {history.failed ? (
        <button onClick={history.retry}>Retry visit history</button>
      ) : !history.data ? (
        <p>Loading visits…</p>
      ) : !history.data.timeline.length ? (
        <p>No recorded visits.</p>
      ) : (
        <JourneyMap
          run={run}
          history={history.data}
          cameras={feed.data ?? []}
          loading={!feed.failed && !feed.data}
          graph={graph.data}
          layouts={layouts}
        />
      )}
      {feed.failed && (
        <button onClick={feed.retry}>Camera footage unavailable · Retry</button>
      )}
      {graph.failed && (
        <button onClick={graph.retry}>
          Travel estimates unavailable · Retry
        </button>
      )}
    </section>
  );
}

function JourneyMap({
  run,
  history,
  cameras,
  loading,
  graph,
  layouts,
}: {
  run: Run;
  history: Journey;
  cameras: Camera[];
  loading: boolean;
  graph?: Graph;
  layouts: Layout[];
}) {
  const id = run.id;
  const visits = history.timeline;
  const [index, choose] = useState(0),
    [playing, play] = useState(false),
    [between, bridge] = useState(false),
    [ended, complete] = useState(false);
  const [generation, reset] = useState(0);
  const current = visits[index];
  const [inspect, focus] = useState<number>(),
    [edge, examine] = useState<number>();
  const [layoutId, select] = useState(""),
    [ratio, resize] = useState(1.5);
  const layout = layouts.find((l) => l.id === layoutId);
  const [planError, failedPlan] = useState(false);
  const plan = layout?.plan;
  useEffect(() => {
    failedPlan(false);
    if (!plan) return;
    const img = new Image();
    img.onload = () => resize(img.naturalWidth / img.naturalHeight);
    img.onerror = () => failedPlan(true);
    img.src = "/v1/runs/" + id + "/maps/plan/" + plan;
    return () => {
      img.onload = null;
      img.onerror = null;
    };
  }, [id, plan]);
  const links = transitions(history, graph?.edges ?? []);
  const transition = links[edge ?? (between ? index : index - 1)];
  const ids = run.payload.sources.map((c) => c.camera).sort((a, b) => a - b);
  const name = (camera: number) =>
    cameras.find((c) => c.camera === camera)?.name ?? "Camera " + label(camera);
  const width = 600,
    height = layout?.plan ? 600 / ratio : 400;
  const nodes = ids.map((camera, i) => {
    const angle = (2 * Math.PI * i) / ids.length;
    const [x, y] =
      layout?.positions[camera] ??
      (ids.length === 1
        ? [0.5, 0.5]
        : [0.5 + 0.36 * Math.sin(angle), 0.5 - 0.36 * Math.cos(angle)]);
    return {
      camera,
      x: x * width,
      y: y * height,
      entries: visits.flatMap((v, j) => (v.camera === camera ? [j] : [])),
    };
  });
  const inspected = inspect ?? current.camera;
  const finish = useCallback(() => {
    if (index + 1 < visits.length) bridge(true);
    else {
      play(false);
      complete(true);
    }
  }, [index, visits.length]);
  useEffect(() => {
    if (!playing || !between) return;
    const timer = setTimeout(() => {
      choose(index + 1);
      bridge(false);
      focus(undefined);
      examine(undefined);
    }, 1500);
    return () => clearTimeout(timer);
  }, [playing, between, index]);
  function seek(i: number) {
    play(false);
    bridge(false);
    complete(false);
    focus(undefined);
    examine(undefined);
    choose(i);
    reset((n) => n + 1);
  }
  function inspectCamera(camera: number) {
    if (!playing) {
      focus(camera);
      examine(undefined);
    }
  }
  function inspectLink(i: number) {
    if (!playing) {
      examine(i);
      focus(undefined);
    }
  }
  const seen = visits.slice(0, index).some((v) => v.camera === current.camera);
  return (
    <>
      <div className="journeyTools">
        <JourneyExport
          run={run}
          history={history}
          links={links}
          name={name}
          version={
            graph?.graph?.id === run.graph_id && !loading && cameras.length
              ? (graph?.graph?.version ??
                graph?.graph?.config?.version ??
                "unknown")
              : ""
          }
          pause={() => play(false)}
        />
        <button
          className="pv-secondary"
          disabled={index === 0}
          onClick={() => seek(index - 1)}
        >
          Previous visit
        </button>
        <button
          className="journeyPlay"
          disabled={loading}
          onClick={() => {
            if (ended) seek(0);
            focus(undefined);
            examine(undefined);
            play(!playing);
          }}
        >
          {playing
            ? "Pause journey"
            : ended
              ? "Replay journey"
              : "Play journey"}
        </button>
        <button
          className="pv-secondary"
          disabled={index + 1 === visits.length}
          onClick={() => seek(index + 1)}
        >
          Next visit
        </button>
        {layouts.length > 0 && (
          <label>
            Layout{" "}
            <select value={layoutId} onChange={(e) => select(e.target.value)}>
              <option value="">Schematic</option>
              {layouts.map((l, i) => (
                <option key={l.id} value={l.id}>
                  Revision {layouts.length - i} ·{" "}
                  {l.plan ? "Floor plan" : "Layout"}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      <small>
        Up to 3 seconds per sighting, ordered by start time. Breaks skip unseen
        intervals. Timing evidence uses the original recording graph.
      </small>
      <div className="journeyBoard">
        <div>
          <svg
            className="cameraDiagram"
            viewBox={[-34, -36, width + 68, height + 90].join(" ")}
            role="group"
            aria-label="Camera connections and visit order"
          >
            {layout?.plan && !planError && (
              <image
                width={width}
                height={height}
                href={"/v1/runs/" + id + "/maps/plan/" + layout.plan}
              />
            )}
            {!layout?.plan &&
              graph?.edges
                ?.filter((e) => e.adjacent || e.overlap)
                .map((e) => {
                  const a = nodes.find((n) => n.camera === e.source),
                    b = nodes.find((n) => n.camera === e.target);
                  return a && b ? (
                    <line
                      key={e.source + "-" + e.target}
                      x1={a.x}
                      x2={b.x}
                      y1={a.y}
                      y2={b.y}
                      stroke="#cedfdf"
                      strokeWidth="2"
                    />
                  ) : null;
                })}
            {!layout?.plan &&
              links.map((t) => {
                const a = nodes.find((n) => n.camera === t.from.camera),
                  b = nodes.find((n) => n.camera === t.to.camera);
                if (!a || !b || a === b) return null;
                const dx = b.x - a.x,
                  dy = b.y - a.y,
                  d = Math.hypot(dx, dy) || 1;
                // Bend inward when the outer arc would cross an unrelated camera.
                const mx = (a.x + b.x) / 2,
                  my = (a.y + b.y) / 2;
                const crowded = nodes.some(
                  (n) =>
                    n !== a && n !== b && Math.hypot(n.x - mx, n.y - my) < 76,
                );
                const side =
                  crowded && (width / 2 - mx) * -dy + (height / 2 - my) * dx < 0
                    ? -1
                    : 1;
                const curve = side * (crowded ? 68 : 38);
                const color = t.uncertain ? "#b45309" : "#0f766e";
                const path =
                  "M" +
                  a.x +
                  " " +
                  a.y +
                  " Q" +
                  ((a.x + b.x) / 2 - (dy / d) * curve) +
                  " " +
                  ((a.y + b.y) / 2 + (dx / d) * curve) +
                  " " +
                  b.x +
                  " " +
                  b.y;
                return (
                  <g
                    key={t.i}
                    tabIndex={0}
                    role="button"
                    aria-label={
                      "Inspect transition " + (t.i + 1) + " to " + (t.i + 2)
                    }
                    onFocus={() => inspectLink(t.i)}
                    onMouseEnter={() => inspectLink(t.i)}
                    onClick={() => {
                      play(false);
                      examine(t.i);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        play(false);
                        examine(t.i);
                      }
                    }}
                  >
                    <path
                      d={path}
                      stroke="transparent"
                      strokeWidth="18"
                      fill="none"
                    />
                    <path
                      d={path}
                      stroke={color}
                      strokeWidth={transition === t ? 6 : 3}
                      strokeDasharray={t.uncertain ? "3 8" : "10 6"}
                      fill="none"
                    />
                    <polygon
                      points="-8,-7 9,0 -8,7"
                      fill={color}
                      transform={
                        "translate(" +
                        (mx - ((dy / d) * curve) / 2) +
                        " " +
                        (my + ((dx / d) * curve) / 2) +
                        ") rotate(" +
                        (Math.atan2(dy, dx) * 180) / Math.PI +
                        ")"
                      }
                    />
                  </g>
                );
              })}
            {nodes.map((n) => {
              const active = n.camera === current.camera && !between;
              const symbol = (
                <>
                  <circle
                    cx={n.x}
                    cy={n.y}
                    r={25}
                    fill={
                      active
                        ? "#064e45"
                        : n.entries.length
                          ? "#ccfbf1"
                          : "#e4efed"
                    }
                    stroke={active ? "#14b8a6" : "#739a95"}
                    strokeWidth={active ? 6 : 2}
                  />
                  <text
                    x={n.x}
                    y={n.y + 6}
                    textAnchor="middle"
                    fontSize="19"
                    fontWeight="700"
                    fill={active ? "white" : "#143f40"}
                  >
                    {label(n.camera)}
                  </text>
                  {!!n.entries.length && (
                    <text
                      x={n.x}
                      y={n.y + 46}
                      fontSize="16"
                      textAnchor="middle"
                      stroke="white"
                      strokeWidth="4"
                      paintOrder="stroke"
                      fill="#153b38"
                    >
                      {n.entries.map((i) => i + 1).join(" · ")}
                    </text>
                  )}
                </>
              );
              return n.entries.length ? (
                <a
                  key={n.camera}
                  href={cameraUrl(
                    id,
                    n.camera,
                    undefined,
                    visits[n.entries[0]].start,
                  )}
                  aria-label={
                    name(n.camera) +
                    " · Visits " +
                    n.entries.map((i) => i + 1).join(", ")
                  }
                  aria-current={active}
                  onMouseEnter={() => inspectCamera(n.camera)}
                  onFocus={() => inspectCamera(n.camera)}
                  onClick={(e) => {
                    e.preventDefault();
                    seek(n.entries[0]);
                    focus(n.camera);
                  }}
                >
                  {symbol}
                </a>
              ) : (
                <g key={n.camera}>{symbol}</g>
              );
            })}
          </svg>
          <small>
            Numbers below cameras show observed visit order.{" "}
            {layout?.plan
              ? "Pins show camera locations only."
              : "Gray shows connectivity. Dashed links are inferred, amber dots indicate uncertainty."}{" "}
            Travel between cameras is unobserved.
          </small>
          {planError && (
            <p role="alert">
              Floor plan unavailable. Showing saved camera positions.
            </p>
          )}
          <div className="journeyEdges">
            {links.map((t) => (
              <button
                key={t.i}
                aria-pressed={transition === t}
                className={t.uncertain ? "uncertain" : ""}
                onFocus={() => inspectLink(t.i)}
                onMouseEnter={() => inspectLink(t.i)}
                onClick={() => {
                  play(false);
                  examine(t.i);
                }}
              >
                {t.i + 1} → {t.i + 2} · {t.uncertain ? "Uncertain" : "Inferred"}
                {t.missing != null && t.missing > 0
                  ? " · Gap " + stamp(t.missing)
                  : ""}
              </button>
            ))}
          </div>
          {transition && <Connection item={transition} />}
        </div>
        <aside>
          <h3 aria-live="polite">
            {between
              ? "Between visits " + (index + 1) + " and " + (index + 2)
              : "Visit " +
                (index + 1) +
                " of " +
                visits.length +
                " · " +
                name(current.camera) +
                (seen ? " · Return visit" : "")}
          </h3>
          {between ? (
            <p>
              {links[index].missing
                ? "Missing coverage · " + stamp(links[index].missing)
                : "Switching views"}{" "}
              · No footage inferred
            </p>
          ) : (
            <>
              <p>{range(current)}</p>
              {loading ? (
                <p>Checking footage…</p>
              ) : (
                <JourneyClip
                  key={current.key + ":" + generation}
                  run={id}
                  identity={history.identity}
                  visit={current}
                  camera={cameras.find((c) => c.camera === current.camera)}
                  playing={playing}
                  finish={finish}
                />
              )}
            </>
          )}
          <h4>{name(inspected)} · Sightings</h4>
          <div className="cameraVisits">
            {visits.map((v, i) =>
              v.camera !== inspected ? null : (
                <section key={v.key}>
                  <button
                    aria-pressed={i === index && !between}
                    onClick={() => seek(i)}
                  >
                    Visit {i + 1} · {range(v)}
                  </button>
                  <div>
                    {history.crops
                      .filter((c) => c.key === v.key)
                      .map((c) => (
                        <a
                          key={c.frame}
                          href={cameraUrl(
                            id,
                            v.camera,
                            c.frame,
                            c.timestamp_us / 1e6,
                          )}
                        >
                          <img
                            loading="lazy"
                            src={
                              "/v1/runs/" +
                              id +
                              "/crops/" +
                              encodeURIComponent(v.key) +
                              "/" +
                              c.frame
                            }
                            alt={"Visit " + (i + 1) + " frame " + c.frame}
                          />
                        </a>
                      ))}
                  </div>
                  <a href={cameraUrl(id, v.camera, undefined, v.start)}>
                    Open visit {i + 1} in camera
                  </a>
                </section>
              ),
            )}
          </div>
        </aside>
      </div>
      <VisitStrip
        run={id}
        visits={visits}
        active={between ? "" : current.key}
        onSelect={(v) => seek(visits.indexOf(v))}
      />
      <div className="visitMap">
        {nodes.map((n) => (
          <section className={n.entries.length ? "visited" : ""} key={n.camera}>
            <strong>{name(n.camera)}</strong>
            {n.entries.length ? (
              n.entries.map((i, j) => (
                <button
                  key={i}
                  aria-pressed={!between && i === index}
                  onClick={() => seek(i)}
                >
                  Visit {i + 1}
                  {j ? " · Return" : ""} · {stamp(visits[i].start)}
                </button>
              ))
            ) : (
              <small>No sighting</small>
            )}
          </section>
        ))}
      </div>
    </>
  );
}
