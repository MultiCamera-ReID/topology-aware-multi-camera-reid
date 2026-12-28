export type Segment = {
  starts_at: string;
  ends_at: string;
  stages: Record<string, string> | null;
};
export function indexState(segment: Segment) {
  const values = Object.values(segment.stages ?? {});
  if (values.some((x) => ["failed", "blocked"].includes(x))) return "Failed";
  if (values.includes("leased")) return "Processing";
  if (values.includes("pending")) return "Queued";
  if (values.includes("evicted")) return "Expired";
  if (values.length === 3 && values.every((x) => x === "complete"))
    return "Searchable";
  return values.length ? "Partial" : "Unprocessed";
}


export type ArchiveClip = {
  id: string;
  camera: string;
  start: string;
  end: string;
  issue: string | null;
  native: boolean;
  segments: Segment[];
};

export type ArchiveDay = {
  day: string;
  start: string;
  end: string;
  recordings: ArchiveClip[];
};

export const coverageLabels = {
  ready: "Searchable",
  recorded: "Watch only",
  unavailable: "Unavailable",
  gap: "No recording",
} as const;

export type CoverageKind = keyof typeof coverageLabels;
export type CoverageInterval = {
  start: number;
  end: number;
  kind: CoverageKind;
  clip?: ArchiveClip;
  explanation?: string;
};

export function coverageIntervals(clips: ArchiveClip[], start: number, end: number) {
  const edges = new Set([start, end]);
  const include = (value: number) => { if (value > start && value < end) edges.add(value); };
  const recordings = clips.filter(clip => Date.parse(clip.end) > Date.parse(clip.start)).map(clip => ({
    clip, start: Date.parse(clip.start), end: Date.parse(clip.end),
    segments: clip.segments.map(segment => ({
      start: Date.parse(segment.starts_at), end: Date.parse(segment.ends_at),
      state: indexState(segment),
    })),
  }));

  for (const row of recordings) {
    include(row.start);
    include(row.end);
    for (const segment of row.segments) {
      include(Math.max(row.start, segment.start));
      include(Math.min(row.end, segment.end));
    }
  }

  const boundaries = [...edges].sort((a, b) => a - b);
  const intervals: CoverageInterval[] = [];
  for (let i = 1; i < boundaries.length; i++) {
    const start = boundaries[i - 1], end = boundaries[i];
    const matches = recordings.filter(row => row.start < end && row.end > start);
    const row = matches[0];
    let next: CoverageInterval;
    if (!row) {
      next = { start, end, kind: "gap" };
    } else if (matches.length > 1 || row.clip.issue) {
      next = { start, end, kind: "unavailable",
        explanation: matches.length > 1 ? "Overlapping recordings. Check the source in Setup." : row.clip.issue ?? undefined };
    } else {
      const segment = row.segments.find(span => span.start <= start && span.end >= end);
      next = { start, end, clip: row.clip, kind: segment?.state === "Searchable" ? "ready" : "recorded",
        explanation: segment?.state ?? "No index for this interval. Check the schedule in Setup." };
    }
    const previous = intervals.at(-1);
    if (previous?.kind === next.kind && previous.clip?.id === next.clip?.id &&
        previous.explanation === next.explanation) previous.end = next.end;
    else intervals.push(next);
  }
  return intervals;
}

export function minuteOnDay(day: { start: string; end: string }, minute: string, zone: string) {
  const start = Date.parse(day.start);
  if (!minute) return start;
  const formatter = new Intl.DateTimeFormat("en-GB", {
    timeZone: zone, hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  });
  // Search in absolute time to handle DST gaps and the repeated hour.
  for (let at = start; at < Date.parse(day.end); at += 60_000) {
    if (formatter.format(at) === minute) return at;
  }
  return null;
}
