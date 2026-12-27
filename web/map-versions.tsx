import { useEffect, useRef, useState } from "react";
import { connectionKey } from "./map-generation";
import type { Edge, HistoryEntry, Revision } from "./topology-map";

function Preview({ revision }: { revision: Revision }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const draw = canvas.current?.getContext("2d");
    if (!draw) return;
    draw.clearRect(0, 0, 240, 144);
    const ids = [...new Set([
      ...Object.keys(revision.layout),
      ...revision.edges.flatMap((edge) => [edge.source_camera_id, edge.target_camera_id]),
    ])];
    const points = Object.fromEntries(ids.map((id, i) => [
      id, revision.layout[id] ?? { x: 70 + (i % 6) * 240, y: 65 + Math.floor(i / 6) * 130 },
    ]));
    const all = Object.values(points);
    if (!all.length) {
      draw.fillStyle = "#4b6871";
      draw.font = "13px system-ui";
      draw.fillText("No cameras placed", 16, 30);
      return;
    }
    const minX = Math.min(...all.map((p) => p.x));
    const minY = Math.min(...all.map((p) => p.y));
    const scale = Math.min(2, 212 / (Math.max(...all.map((p) => p.x)) - minX || 1),
      116 / (Math.max(...all.map((p) => p.y)) - minY || 1));
    const point = (id: string) => [14 + (points[id].x - minX) * scale, 14 + (points[id].y - minY) * scale];
    draw.strokeStyle = "#387b72";
    draw.lineWidth = 2;
    for (const edge of revision.edges) {
      const [x, y] = point(edge.source_camera_id);
      const [tx, ty] = point(edge.target_camera_id);
      draw.setLineDash(edge.relationship === "overlap" ? [4, 3] : []);
      draw.beginPath();
      draw.moveTo(x, y);
      draw.lineTo(tx, ty);
      draw.stroke();
      if (edge.relationship === "transition") {
        const angle = Math.atan2(ty - y, tx - x);
        const midX = (x + tx) / 2;
        const midY = (y + ty) / 2;
        draw.beginPath();
        draw.moveTo(midX - 7 * Math.cos(angle - 0.6), midY - 7 * Math.sin(angle - 0.6));
        draw.lineTo(midX, midY);
        draw.lineTo(midX - 7 * Math.cos(angle + 0.6), midY - 7 * Math.sin(angle + 0.6));
        draw.stroke();
      }
    }
    draw.fillStyle = "#17363e";
    for (const id of ids) {
      const [x, y] = point(id);
      draw.beginPath();
      draw.arc(x, y, 4, 0, 2 * Math.PI);
      draw.fill();
    }
  }, [revision]);
  return <canvas className="map-version-preview" ref={canvas} width={240} height={144}
    role="img" aria-label={`Layout preview for revision ${revision.revision}`} />;
}

function diff(before: Revision, after: Revision) {
  const key = (edge: Edge) => JSON.stringify([connectionKey(edge), edge.effective_from, edge.effective_to]);
  const original = new Map(before.edges.map((edge) => [key(edge), edge]));
  const compared = new Map(after.edges.map((edge) => [key(edge), edge]));
  const layoutChanges = new Set([...Object.keys(before.layout), ...Object.keys(after.layout)]);
  return {
    added: after.edges.filter((edge) => !original.has(key(edge))),
    removed: before.edges.filter((edge) => !compared.has(key(edge))),
    changed: after.edges.filter((edge) => {
      const old = original.get(key(edge));
      return old && JSON.stringify(old) !== JSON.stringify(edge);
    }),
    moved: [...layoutChanges].filter((id) => before.layout[id]?.x !== after.layout[id]?.x ||
      before.layout[id]?.y !== after.layout[id]?.y),
  };
}

export function MapVersions({
  history, latest, active, zone, busy, formatEdge, name, read, restore, loadLatest,
}: {
  history: HistoryEntry[];
  latest: Revision;
  active: number | null;
  zone: string;
  busy: boolean;
  formatEdge: (edge: Edge) => string;
  name: (id: string) => string;
  read: (version: number) => Promise<Revision>;
  restore: (version: Revision) => void;
  loadLatest: () => void;
}) {
  const [version, setVersion] = useState<Revision>();
  const [compared, setCompared] = useState<Revision>();
  const [comparison, setComparison] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function open(id: number, compare = false) {
    setLoading(true);
    setError("");
    try {
      const selected = id === latest.revision ? latest : await read(id);
      if (compare) setCompared(selected);
      else {
        setVersion(selected);
        setComparison("");
        setCompared(undefined);
        const previous = history.find((entry) => entry.revision < selected.revision);
        if (previous) {
          setCompared(await read(previous.revision));
          setComparison(String(previous.revision));
        }
      }
    } catch (failure) {
      setError(String(failure));
    } finally {
      setLoading(false);
    }
  }

  const changes = version && compared ? diff(compared, version) : null;
  return (
    <details className="site-map-history">
      <summary>Version history</summary>
      {!history.length && <p>No published map yet.</p>}
      {history.length > 0 && (
        <ul className="map-version-list">
          {history.map((entry) => (
            <li key={entry.revision}>
              <button disabled={busy || loading} aria-pressed={version?.revision === entry.revision}
                onClick={() => void open(entry.revision)}>Inspect revision {entry.revision}</button>
              <span>{new Date(entry.created_at).toLocaleString(undefined, {timeZone: zone})} · {entry.edge_count} connections</span>
              {entry.revision === latest.revision && <span className="ops-pill">Latest</span>}
              {entry.revision === active && <span className="ops-pill">Used for search</span>}
            </li>
          ))}
        </ul>
      )}
      {error && <p role="alert">{error}</p>}
      {version && (
        <section aria-label={`Revision ${version.revision} preview`} className="site-map-review">
          <h3>Revision {version.revision}</h3>
          <Preview revision={version} />
          <p>{Object.keys(version.layout).length} camera positions saved · {version.edges.length} connections</p>
          <div className="site-map-actions">
            <button disabled={busy || loading} onClick={() => restore(version)}>Restore into draft</button>
            {history.length > 1 && (
              <label>Compare with{" "}
                <select disabled={loading} value={comparison} onChange={(event) => {
                  setComparison(event.target.value);
                  setCompared(undefined);
                  if (event.target.value) void open(Number(event.target.value), true);
                }}>
                  <option value="">Choose a revision</option>
                  {history.filter((item) => item.revision !== version.revision)
                    .map((item) => <option key={item.revision} value={item.revision}>Revision {item.revision}</option>)}
                </select>
              </label>
            )}
          </div>
          {changes && compared && (
            <div className="map-version-comparison">
              <Preview revision={compared} />
              <div>
                <h3>Changes from revision {compared.revision} to {version.revision}</h3>
                <p>{changes.added.length} added · {changes.removed.length} removed · {changes.changed.length} edited · {changes.moved.length} camera layout changes</p>
                <ul>
                  {changes.added.map((edge, index) => <li key={`add-${index}`}>Added {formatEdge(edge)}</li>)}
                  {changes.removed.map((edge, index) => <li key={`remove-${index}`}>Removed {formatEdge(edge)}</li>)}
                  {changes.changed.map((edge, index) => <li key={`change-${index}`}>Edited {formatEdge(edge)}</li>)}
                  {changes.moved.map((camera) => <li key={camera}>Layout changed for {name(camera)}</li>)}
                </ul>
              </div>
            </div>
          )}
        </section>
      )}
      <button disabled={busy || !latest.revision} onClick={loadLatest}>Load latest published map</button>
    </details>
  );
}
