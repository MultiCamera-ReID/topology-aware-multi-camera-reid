export type ExactWindow = { start: string; end: string };

export function durationLabel(ms: number) {
  if (ms < 1000) return "<1 sec";
  const seconds = Math.floor(ms / 1000);
  return [Math.floor(seconds / 86400), Math.floor(seconds / 3600) % 24,
    Math.floor(seconds / 60) % 60, seconds % 60]
    .map((n, i) => n ? n + [" d", " hr", " min", " sec"][i] : "")
    .filter(Boolean).join(" ");
}

// Resolve wall times in the site's zone, independent of the browser's clock.
// Try offsets either side of a daylight-saving transition and round-trip.
export function instant(input: string, zone: string) {
  const wall = Date.parse(input + "Z");
  if (!Number.isFinite(wall)) return NaN;
  const formatter = new Intl.DateTimeFormat("sv-SE", {
    timeZone: zone, dateStyle: "short", timeStyle: "medium", hourCycle: "h23",
  });
  const offset = (at: number) =>
    Date.parse(formatter.format(at).replace(" ", "T") + "Z") - at;
  const offsets = new Set([offset(wall - 86400000), offset(wall + 86400000)]);
  const matches = [...offsets].filter(o => offset(wall - o) === o);
  return matches.length === 1 ? wall - matches[0] : NaN;
}

export function searchWindow(from: string, until: string, zone: string, exact?: ExactWindow) {
  if (!exact && !from && !until) return { error: "", duration: "" };
  if (!exact && (!from || !until))
    return { error: !from ? "Add a start time." : "Add an end time.", duration: "" };
  const start = exact ? Date.parse(exact.start) : instant(from, zone);
  const end = exact ? Date.parse(exact.end) : instant(until, zone);
  const ms = end - start;
  const error = !Number.isFinite(ms) ? "Choose a valid, unambiguous time in " + zone + "."
    : ms === 0 ? "Start and end are the same. Choose a later end time."
    : ms < 0 ? "End is before Start. For overnight footage, choose the next date for End."
    : ms > 31 * 86400000 ? "Choose a shorter range. Search up to 31 days at once."
    : "";
  return { error, duration: ms > 0 ? durationLabel(ms) : ms === 0 ? "0 min" : "" };
}
