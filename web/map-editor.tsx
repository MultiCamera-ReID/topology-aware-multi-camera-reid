import { useEffect, useRef, useState } from "react";
import "./map-editor.css";

type Point = [number, number];
type Edge = {
  source: number;
  target: number;
  adjacent: boolean;
  overlap: boolean;
  seconds?: number[] | null;
  gap_m?: number;
};
type Route = {
  source: number;
  target: number;
  kind: "link" | "overlap" | "blocked";
  minimum: number;
  maximum: number;
  speed: number;
  distance: number | null;
  confirmed: boolean;
};
type Draft = {
  positions: Record<number, Point>;
  plan: string | null;
  width_m: number | null;
  routes: Route[];
};
type Saved = Draft & {
  id: string;
  parent: string | null;
  scoring: string;
  base: string;
};
type Result = {
  tracks: number;
  original: number;
  revised: number;
  reasons: Record<string, number>;
  changed: string[];
  before: Record<string, string>;
  after: Record<string, string>;
};
type Props = {
  onSaved?: () => void;
  run: string;
  cameras: number[];
  name: (id: number) => string;
  edges: Edge[];
};
const pair = (r: Pick<Route, "source" | "target">) =>
  r.source + " → " + r.target;
const describe = (r: Route) =>
  pair(r) +
  " · " +
  r.kind +
  (r.kind === "blocked"
    ? ""
    : " · " +
      r.minimum +
      "–" +
      r.maximum +
      " s" +
      (r.distance === null
        ? ""
        : " · " + r.distance + " m at " + r.speed + " m/s"));
const original = (e?: Edge) =>
  !e
    ? "Unknown"
    : (e.overlap ? "Overlap" : e.adjacent ? "Link" : "Non-adjacent") +
      (e.seconds
        ? " · " + e.seconds[0].toFixed(1) + "–" + e.seconds[2].toFixed(1) + " s"
        : "") +
      (e.gap_m != null ? " · " + e.gap_m.toFixed(1) + " m" : "");
const clamp = (v: number) => Math.min(1, Math.max(0, v));
async function request(url: string, body?: File | object) {
  const response = await fetch(
    url,
    body === undefined
      ? {}
      : body instanceof File
        ? { method: "POST", body }
        : {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          },
  );
  const value = await response.json().catch(() => {
    throw Error("Map service unavailable. Retry.");
  });
  if (!response.ok)
    throw Error(
      typeof value.detail === "string"
        ? value.detail
        : value.detail?.[0]?.msg || "Check the map settings.",
    );
  return value;
}
function layout(d: Draft): Draft {
  return {
    positions: d.positions,
    plan: d.plan,
    width_m: d.width_m,
    routes: d.routes,
  };
}
export function MapEditor({ run, cameras, name, edges, onSaved }: Props) {
  const api = "/v1/runs/" + run + "/maps";
  const initial: Draft = {
    plan: null,
    width_m: null,
    routes: [],
    positions: Object.fromEntries(
      cameras.map((id, i) => {
        const angle = (i * 2 * Math.PI) / cameras.length;
        return [
          id,
          cameras.length === 1
            ? [0.5, 0.5]
            : [0.5 + 0.36 * Math.sin(angle), 0.5 - 0.36 * Math.cos(angle)],
        ];
      }),
    ),
  };
  const [list, setList] = useState<Saved[]>([]),
    [base, setBase] = useState<Saved>(),
    [draft, set] = useState<Draft>(initial);
  const [source, from] = useState(cameras[0]),
    [target, to] = useState(cameras[1]);
  const [error, fail] = useState(""),
    [busy, wait] = useState(""),
    [result, show] = useState<Result | null>(null);
  const [ratio, size] = useState(1.5),
    [measure, mark] = useState<Point[] | null>(null),
    [length, metres] = useState(1);
  const board = useRef<HTMLDivElement>(null);
  const saved = base ? layout(base) : initial;
  const dirty = JSON.stringify(layout(draft)) !== JSON.stringify(saved);
  const changed = draft.routes.filter(
    (r) => !saved.routes.some((s) => JSON.stringify(s) === JSON.stringify(r)),
  );
  const removed = saved.routes.filter(
    (r) => !draft.routes.some((s) => pair(r) === pair(s)),
  );
  const changedTracks = new Set(result?.changed);
  function previous(r: Route) {
    const prior = saved.routes.find((item) => pair(item) === pair(r));
    return prior ? describe(prior) : original(find(r));
  }
  const find = (r: Pick<Route, "source" | "target">) =>
    edges.find((e) => pair(e) === pair(r));
  const route = draft.routes.find(
    (r) => r.source === source && r.target === target,
  );
  const selected = find({ source, target });
  const point = (e: React.PointerEvent | React.MouseEvent): Point => {
    const rect = board.current!.getBoundingClientRect();
    return [
      clamp((e.clientX - rect.left) / rect.width),
      clamp((e.clientY - rect.top) / rect.height),
    ];
  };
  const dist = (a: Point, b: Point) =>
    Math.hypot(a[0] - b[0], (a[1] - b[1]) / ratio);
  const update = (patch: Partial<Draft>) => {
    fail("");
    set((d) => ({ ...d, ...patch }));
  };
  const move = (id: number, p: Point) =>
    update({ positions: { ...draft.positions, [id]: p } });
  function edit(patch: Partial<Route> | null) {
    const remaining = draft.routes.filter((r) => r !== route);
    if (patch) {
      const r: Route = route ?? {
        source,
        target,
        kind: "link",
        minimum: 0,
        maximum: 120,
        speed: 2,
        distance: null,
        confirmed: false,
      };
      remaining.push({ ...r, ...patch });
    }
    update({
      routes: remaining.sort((a, b) => pair(a).localeCompare(pair(b))),
    });
  }
  async function runTask(label: string, fn: () => Promise<void>) {
    wait(label);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait("");
    }
  }
  async function select(s?: Saved) {
    setBase(s);
    set(s ? layout(s) : initial);
    show(null);
    mark(null);
    if (s?.routes.length) show(await request(api + "/" + s.id + "/result"));
  }
  useEffect(() => {
    void runTask("Loading revisions", async () => setList(await request(api)));
  }, [api]);
  const upload = (file: File) =>
    runTask("Rendering plan", async () => {
      if (file.size > 6 * 1024 * 1024)
        throw Error("Choose a plan up to 6 MiB.");
      const { id } = await request(api + "/plan", file);
      update({ plan: id, width_m: null });
      mark(null);
    });
  const save = () =>
    runTask("Saving revision", async () => {
      const s: Saved = await request(api, {
        ...layout(draft),
        parent: base?.id ?? null,
      });
      setList([s, ...list.filter((item) => item.id !== s.id)]);
      onSaved?.();
      await select(s);
    });
  const valid = draft.routes.every(
    (r) =>
      r.kind === "blocked" ||
      (r.minimum >= 0 &&
        r.minimum <= r.maximum &&
        r.maximum <= 86400 &&
        r.speed > 0 &&
        r.speed <= 200 &&
        (r.distance == null ||
          (r.confirmed &&
            r.distance >= 0 &&
            r.distance / r.speed <= r.maximum))),
  );
  const numeric = (
    title: string,
    value: number | null,
    change: (v: number | null) => void,
  ) => (
    <label>
      {title}
      <input
        type="number"
        step="any"
        min="0"
        value={value ?? ""}
        onChange={(e) =>
          change(e.target.value === "" ? null : Number(e.target.value))
        }
      />
    </label>
  );
  const draw = edges
    .filter(
      (e) =>
        cameras.includes(e.source) &&
        cameras.includes(e.target) &&
        (e.adjacent || e.overlap) &&
        !draft.routes.some((r) => pair(r) === pair(e)),
    )
    .map((e) => ({
      ...e,
      kind: e.overlap ? "overlap" : "link",
      manual: false,
    }));
  return (
    <section className="mapEdit">
      <fieldset disabled={!!busy}>
        <div className="editBar">
          <label>
            Map revision
            <select
              value={base?.id ?? ""}
              onChange={(e) => {
                const s = list.find((r) => r.id === e.target.value);
                void runTask("Opening revision", () => select(s));
              }}
            >
              <option value="">Original · recorded results</option>
              {list.map((s, i) => (
                <option key={s.id} value={s.id}>
                  Revision {list.length - i} · {s.id.slice(0, 8)} ·{" "}
                  {s.routes.length} edits
                </option>
              ))}
            </select>
          </label>
          <button
            onClick={() =>
              void runTask("Restoring", () =>
                select(list.find((s) => s.id === base?.parent)),
              )
            }
            disabled={!base}
          >
            Revert to previous
          </button>
          <button
            disabled={!dirty}
            onClick={() => {
              set(saved);
              mark(null);
              fail("");
            }}
          >
            Discard draft
          </button>
        </div>
        <div className="graphLayout">
          <section className="pv-panel">
            <h2>Camera layout</h2>
            <p>
              Drag cameras or use arrow keys. Layout and scale changes leave
              scoring unchanged.
            </p>
            <div
              ref={board}
              className="planBoard"
              style={{
                aspectRatio: draft.plan ? ratio : 1.5,
                cursor: measure ? "crosshair" : undefined,
              }}
              onClick={(e) => {
                if (measure) mark([...measure.slice(-1), point(e)]);
              }}
            >
              {draft.plan && (
                <img
                  key={draft.plan}
                  src={api + "/plan/" + draft.plan}
                  alt="Floor plan"
                  onLoad={(e) =>
                    size(
                      e.currentTarget.naturalWidth /
                        e.currentTarget.naturalHeight,
                    )
                  }
                  onError={() => fail("Could not load this plan.")}
                />
              )}
              <svg viewBox="0 0 1000 1000" preserveAspectRatio="none">
                <defs>
                  <marker
                    id="manualArrow"
                    markerWidth="6"
                    markerHeight="6"
                    refX="3"
                    refY="3"
                    orient="auto"
                  >
                    <path d="M0 0L6 3L0 6Z" fill="#164e63" />
                  </marker>
                </defs>
                {[
                  ...draw,
                  ...draft.routes.map((r) => ({ ...r, manual: true })),
                ].map((r) => {
                  const [x, y] = draft.positions[r.source],
                    [u, v] = draft.positions[r.target];
                  const active = r.source === source && r.target === target;
                  const dx = (v - y) * 0.03,
                    dy = (x - u) * 0.03;
                  return (
                    <polyline
                      key={pair(r)}
                      points={[
                        [x, y],
                        [(x + u) / 2 + dx, (y + v) / 2 + dy],
                        [u, v],
                      ]
                        .map((p) => p.map((n) => n * 1000).join(","))
                        .join(" ")}
                      fill="none"
                      stroke={
                        r.kind === "blocked"
                          ? "#b91c1c"
                          : r.manual
                            ? "#0f766e"
                            : "#64748b"
                      }
                      strokeWidth={active ? 7 : 4}
                      opacity={active || r.manual ? 1 : 0.28}
                      strokeDasharray={
                        r.kind === "overlap"
                          ? "16 10"
                          : r.kind === "blocked"
                            ? "5 8"
                            : undefined
                      }
                      markerMid="url(#manualArrow)"
                    />
                  );
                })}
                {measure?.map(([x, y], i) => (
                  <circle
                    key={i}
                    cx={x * 1000}
                    cy={y * 1000}
                    r="12"
                    fill="#f59e0b"
                  />
                ))}
              </svg>
              {cameras.map((id) => {
                const [x, y] = draft.positions[id];
                return (
                  <button
                    key={id}
                    title={name(id)}
                    aria-label={"Move " + name(id)}
                    className="mapPin"
                    style={{
                      left: x * 100 + "%",
                      top: y * 100 + "%",
                      pointerEvents: measure ? "none" : "auto",
                    }}
                    onPointerDown={(e) =>
                      e.currentTarget.setPointerCapture(e.pointerId)
                    }
                    onPointerMove={(e) => {
                      if (e.currentTarget.hasPointerCapture(e.pointerId))
                        move(id, point(e));
                    }}
                    onKeyDown={(e) => {
                      if (e.key.startsWith("Arrow")) {
                        e.preventDefault();
                        move(id, [
                          clamp(
                            x +
                              (e.key === "ArrowRight"
                                ? 0.01
                                : e.key === "ArrowLeft"
                                  ? -0.01
                                  : 0),
                          ),
                          clamp(
                            y +
                              (e.key === "ArrowDown"
                                ? 0.01
                                : e.key === "ArrowUp"
                                  ? -0.01
                                  : 0),
                          ),
                        ]);
                      }
                    }}
                  >
                    {id}
                  </button>
                );
              })}
            </div>
            <small>
              Gray shows existing routes. Green shows edits. Red indicates a
              block. Dashes indicate overlap.
            </small>
            <label>
              Floor plan · PNG, JPEG, PDF page 1 or simple SVG · 6 MiB
              <input
                type="file"
                accept=".png,.jpg,.jpeg,.pdf,.svg"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) void upload(file);
                  e.target.value = "";
                }}
              />
            </label>
            {draft.plan && (
              <>
                <div className="editBar">
                  <button onClick={() => mark(measure ? null : [])}>
                    {measure ? "Cancel measurement" : "Calibrate scale"}
                  </button>
                  <button
                    onClick={() => {
                      mark(null);
                      update({ plan: null, width_m: null });
                    }}
                  >
                    Remove plan
                  </button>
                  {draft.width_m && (
                    <span>Plan width {draft.width_m.toFixed(2)} m</span>
                  )}
                </div>
                {measure && (
                  <>
                    <p>
                      Select two points on the plan with a known separation.
                      Selected {measure.length} of 2.
                    </p>
                    {numeric("Known length (m)", length, (x) => metres(x ?? 0))}
                    <button
                      disabled={
                        measure.length !== 2 ||
                        !dist(measure[0], measure[1]) ||
                        length <= 0
                      }
                      onClick={() => {
                        update({
                          width_m: length / dist(measure[0], measure[1]),
                        });
                        mark(null);
                      }}
                    >
                      Set scale
                    </button>
                  </>
                )}
              </>
            )}
          </section>
          <aside className="pv-panel">
            <h2>Directional routes</h2>
            {cameras.length < 2 ? (
              <p>Two cameras are required to edit routes.</p>
            ) : (
              <>
                <div className="editBar">
                  {["From", "To"].map((label, i) => (
                    <label key={label}>
                      {label}
                      <select
                        value={i ? target : source}
                        onChange={(e) => {
                          const id = Number(e.target.value);
                          if (i) {
                            if (id === source) from(target);
                            to(id);
                          } else {
                            if (id === target) to(source);
                            from(id);
                          }
                        }}
                      >
                        {cameras.map((id) => (
                          <option key={id} value={id}>
                            {id} · {name(id)}
                          </option>
                        ))}
                      </select>
                    </label>
                  ))}
                </div>
                <small>Original · {original(selected)}</small>
                <label>
                  Direction rule
                  <select
                    value={route?.kind ?? ""}
                    onChange={(e) =>
                      edit(
                        e.target.value
                          ? {
                              kind: e.target.value as Route["kind"],
                              distance: null,
                              confirmed: false,
                            }
                          : null,
                      )
                    }
                  >
                    <option value="">Use original</option>
                    <option value="link">Travel link</option>
                    <option value="overlap">Overlapping views</option>
                    <option value="blocked">Blocked path</option>
                  </select>
                </label>
                {route && route.kind !== "blocked" && (
                  <>
                    <div className="editBar">
                      {numeric("Minimum (s)", route.minimum, (x) =>
                        edit({ minimum: x ?? 0 }),
                      )}
                      {numeric("Maximum (s)", route.maximum, (x) =>
                        edit({ maximum: x ?? 0 }),
                      )}
                    </div>
                    {route.kind === "link" && (
                      <>
                        {numeric(
                          "Measured travel distance (m) · optional",
                          route.distance,
                          (x) => edit({ distance: x, confirmed: false }),
                        )}
                        {draft.width_m && (
                          <button
                            onClick={() =>
                              edit({
                                distance: Number(
                                  (
                                    draft.width_m! *
                                    dist(
                                      draft.positions[source],
                                      draft.positions[target],
                                    )
                                  ).toFixed(2),
                                ),
                                confirmed: false,
                              })
                            }
                          >
                            Copy straight-line distance
                          </button>
                        )}
                        {route.distance !== null && (
                          <>
                            {numeric("Maximum speed (m/s)", route.speed, (x) =>
                              edit({ speed: x ?? 0 }),
                            )}
                            <label>
                              <input
                                type="checkbox"
                                checked={route.confirmed}
                                onChange={(e) =>
                                  edit({ confirmed: e.target.checked })
                                }
                              />{" "}
                              I verified this travel distance against the site
                              calibration.
                            </label>
                          </>
                        )}
                      </>
                    )}
                  </>
                )}
                <small>
                  Each rule applies in the selected direction. Edit the reverse
                  separately.
                </small>
              </>
            )}
            <h3>Preview changes</h3>
            {dirty && !changed.length && !removed.length && (
              <p>Layout only · same scoring</p>
            )}
            {draft.routes.map((r) => (
              <button
                key={pair(r)}
                onClick={() => {
                  from(r.source);
                  to(r.target);
                }}
              >
                {changed.includes(r) && (
                  <>
                    <small>Before · {previous(r)}</small>
                    <br />
                    Draft ·{" "}
                  </>
                )}
                {describe(r)}
              </button>
            ))}
            {removed.map((r) => (
              <p key={pair(r)}>
                Before · {describe(r)}
                <br />
                Restore {pair(r)} · {original(find(r))}
              </p>
            ))}
            {!valid && (
              <p role="alert">
                Check time bounds, speed and distance confirmation.
              </p>
            )}
            <button
              className="mapPrimary"
              disabled={!dirty || !valid}
              onClick={save}
            >
              Save immutable revision
            </button>
            {base && !dirty && (
              <>
                <small>Scoring version · {base.scoring.slice(0, 12)}</small>
                {!!base.routes.length && !result && (
                  <button
                    className="mapPrimary"
                    onClick={() =>
                      void runTask("Reassociating saved tracks", async () =>
                        show(
                          await request(api + "/" + base.id + "/associate", {}),
                        ),
                      )
                    }
                  >
                    Reassociate saved tracks
                  </button>
                )}
              </>
            )}
            <small>
              Reviews are separate. Original searches and person numbers stay
              unchanged.
            </small>
          </aside>
        </div>
      </fieldset>
      <div role="status">{busy || error}</div>
      {result && !dirty && (
        <section className="pv-panel">
          <h2>Association review</h2>
          <p>
            {result.tracks} tracks · {result.original} original groups →{" "}
            {result.revised} revised groups · {result.changed.length} tracks
            changed groups
          </p>
          <p>
            {Object.entries(result.reasons)
              .map(([reason, n]) => reason.replaceAll("_", " ") + " " + n)
              .join(" · ")}
          </p>
          <details>
            <summary>Track memberships · changed tracks first</summary>
            <div className="memberReview">
              <table>
                <thead>
                  <tr>
                    <th>Track</th>
                    <th>Group membership</th>
                    <th>Original</th>
                    <th>Revised</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    ...new Set([
                      ...result.changed,
                      ...Object.keys(result.before),
                    ]),
                  ].map((k) => (
                    <tr key={k}>
                      <td>{k}</td>
                      <td>{changedTracks.has(k) ? "Changed" : "Same"}</td>
                      <td>{result.before[k]}</td>
                      <td>{result.after[k]}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </section>
      )}
    </section>
  );
}
