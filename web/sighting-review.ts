export const batchSize = 12;

export type Verdict = "accepted" | "rejected";
export type Layer = "reviewed" | "possible" | "rejected";
export type ReviewEdit = { track: string; previous?: Verdict; layer: Layer };

// A pending sighting has no decision key, including in the saved review.
export function withVerdict(current: Record<string, Verdict>, track: string, verdict?: Verdict) {
  const next = { ...current };
  if (verdict) next[track] = verdict;
  else delete next[track];
  return next;
}

export function rememberDecision(edits: ReviewEdit[], track: string, previous: Verdict | undefined, layer: Layer) {
  return [...edits.slice(-49), { track, previous, layer }];
}

type Sighting = {
  track_id: string;
  similarity: number;
  topology_score?: number;
  observed_at: string;
};

// One evidence crop per track. Never merge different visits to the same camera.
export function reviewBatch<T extends Sighting>(
  candidates: T[], decisions: Record<string, string>, minimum: number | null,
  includeWeaker: boolean, limit: number,
) {
  const tracks = new Map<string, T>();
  for (const item of candidates) {
    if (decisions[item.track_id] || !Number.isFinite(item.similarity)) continue;
    const previous = tracks.get(item.track_id);
    if (!previous || item.similarity > previous.similarity) tracks.set(item.track_id, item);
  }
  const strong: T[] = [], weak: T[] = [];
  for (const item of tracks.values()) {
    (minimum === null || item.similarity >= minimum ? strong : weak).push(item);
  }
  const compare = (a: T, b: T) =>
    (b.topology_score ?? b.similarity) - (a.topology_score ?? a.similarity) ||
    Date.parse(a.observed_at) - Date.parse(b.observed_at) || a.track_id.localeCompare(b.track_id);
  const ranked = strong.sort(compare);
  const all = includeWeaker ? ranked.concat(weak.sort(compare)) : ranked;
  return { visible: all.slice(0, limit), total: all.length, qualifying: strong.length, weaker: weak.length };
}
