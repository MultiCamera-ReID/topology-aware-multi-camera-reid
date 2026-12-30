import type { JourneyEvidence } from "./journey-review";

export type Point = { x: number; y: number };
export type Layout = Record<string, Point>;
export type Gap = { starts_at: string; ends_at: string; reason: string };
export type RouteCoverage = { camera_id: string; index_gaps?: Gap[] };
export const diagram = { width: 960, height: 480 };

export const cameraKey = (visit: JourneyEvidence) => visit.camera_id ?? visit.camera;

export function chronological<T extends JourneyEvidence>(visits: T[]) {
  return [...visits].sort((a, b) =>
    Date.parse(a.observed_at) - Date.parse(b.observed_at) ||
    a.track_id.localeCompare(b.track_id),
  );
}

export function visitLayout(visits: JourneyEvidence[], layout: Layout) {
  const groups = new Map<string, JourneyEvidence[]>();
  for (const visit of visits) {
    const id = cameraKey(visit);
    const group = groups.get(id) ?? [];
    group.push(visit);
    groups.set(id, group);
  }
  const occupied = new Set<string>();
  const pinned = [...groups.keys()].flatMap((id) => layout[id] ? [layout[id]] : []);
  const low = pinned.length ? Math.min(...pinned.map((point) => point.y)) : 0;
  const high = pinned.length ? Math.max(...pinned.map((point) => point.y)) : 0;
  const fallbackY = pinned.length ? Math.max(low + 225, high + 225) : 0;
  let unplaced = 0;
  const raw = new Map<string, Point>();
  for (const [id, group] of groups) {
    const fallback = {x: (unplaced % 4) * 390, y: fallbackY + Math.floor(unplaced / 4) * 225};
    const pinnedPoint = layout[id];
    const point = pinnedPoint && !occupied.has(`${pinnedPoint.x},${pinnedPoint.y}`) ? pinnedPoint : fallback;
    if (point === fallback) unplaced++;
    occupied.add(`${point.x},${point.y}`);
    const columns = Math.min(4, group.length);
    for (const [index, visit] of group.entries()) {
      raw.set(visit.track_id, {
        x: point.x + ((index % columns) - (columns - 1) / 2) * 105,
        y: point.y + Math.floor(index / columns) * 90,
      });
    }
  }
  const all = [...raw.values()];
  if (!all.length) return raw;
  const minX = Math.min(...all.map((point) => point.x));
  const maxX = Math.max(...all.map((point) => point.x));
  const minY = Math.min(...all.map((point) => point.y));
  const maxY = Math.max(...all.map((point) => point.y));
  const scale = Math.min(1, 770 / Math.max(1, maxX - minX), 345 / Math.max(1, maxY - minY));
  return new Map([...raw].map(([id, point]) => [id, {
    x: diagram.width / 2 + (point.x - (minX + maxX) / 2) * scale,
    y: diagram.height / 2 + (point.y - (minY + maxY) / 2) * scale,
  }]));
}

export function hasRouteGap(from: JourneyEvidence, to: JourneyEvidence, coverage: RouteCoverage[]) {
  const start = Date.parse(from.observed_at);
  const end = Date.parse(to.observed_at);
  return coverage.some((row) => [from.camera_id, to.camera_id].includes(row.camera_id) &&
    row.index_gaps?.some((gap) => Date.parse(gap.starts_at) < end && Date.parse(gap.ends_at) > start));
}
