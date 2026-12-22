import type { Run } from "./src";
export async function get<T>(path: string): Promise<T[]> {
  const response = await fetch("/v1/" + path, {
    signal: AbortSignal.timeout(12000),
    cache: "no-store",
  });
  if (!response.ok) throw Error("Request failed");
  const data = await response.json();
  if (!Array.isArray(data)) throw Error("Unexpected response");
  return data;
}
export async function runs() {
  const list: Run[] = [];
  for (;;) {
    const page = await get<Run>("runs?limit=100&offset=" + list.length);
    list.push(...page);
    if (page.length < 100)
      return list.filter(
        ({ payload }) => !(payload.mode === "scout" && payload.parent_id),
      );
  }
}
export function runName(run: Run) {
  const p = run.payload;
  return (
    (p.mode === "saved"
      ? "SCOUT validation"
      : p.mode === "video"
        ? "Video session"
        : p.parent_id
          ? "SCOUT comparison"
          : "SCOUT sample") +
    " · " +
    run.id.slice(0, 8)
  );
}
