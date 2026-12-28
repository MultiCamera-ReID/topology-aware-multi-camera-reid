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

type Span = { start: number; end: number };

export function missingIntervals(start: number, end: number, spans: Span[]) {
  const gaps: Span[] = [];
  let cursor = start;
  for (const span of [...spans].sort((a, b) => a.start - b.start)) {
    if (span.end <= cursor || span.start >= end) continue;
    if (cursor < span.start) gaps.push({ start: cursor, end: span.start });
    cursor = Math.min(end, span.end);
  }
  if (cursor < end) gaps.push({ start: cursor, end });
  return gaps;
}
