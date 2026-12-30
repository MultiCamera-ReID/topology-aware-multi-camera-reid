/** Shared human-readable site-local formatting and count helpers (EDIT-040). */

export function formatSiteDateTime(
  value: string | number | Date | null | undefined,
  timeZone: string,
  options: { seconds?: boolean; zoneName?: boolean } = {},
): string {
  if (value === null || value === undefined || value === "") return "Unknown time";
  const date = value instanceof Date ? value : new Date(value);
  if (!Number.isFinite(date.getTime())) return "Unknown time";
  const { seconds = true, zoneName = true } = options;
  const formatted = new Intl.DateTimeFormat("en-GB", {
    timeZone,
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    second: seconds ? "2-digit" : undefined,
    hour12: true,
    timeZoneName: zoneName ? "short" : undefined,
  })
    .format(date)
    .replace(/\bam\b/gi, "AM")
    .replace(/\bpm\b/gi, "PM");
  return formatted;
}

export function formatLocalInputDisplay(
  localIso: string,
  timeZone: string,
): string {
  if (!localIso) return "";
  const match = localIso.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?/);
  if (!match) return localIso.replace("T", " ") + " " + timeZone;
  const [, year, month, day, hourRaw, minute, second = "00"] = match;
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const monthLabel = months[Number(month) - 1] ?? month;
  const hour24 = Number(hourRaw);
  const period = hour24 >= 12 ? "PM" : "AM";
  const hour12 = hour24 % 12 || 12;
  return `${Number(day)} ${monthLabel} ${year}, ${hour12}:${minute}:${second} ${period}`;
}

export function pluralCount(count: number, singular: string, plural = singular + "s"): string {
  return `${count.toLocaleString()} ${count === 1 ? singular : plural}`;
}

export type StorageLimitKey = "disk" | "site" | "unknown" | "healthy";

export function describeStorageLimit(input: {
  readError: string;
  freeBytes: number | null | undefined;
  reserveBytes: number;
  diskPaused: boolean;
  usedBytes: number | null | undefined;
  limitBytes: number | null | undefined;
  unmeasuredCrops: number;
}): {
  key: StorageLimitKey;
  limitingResource: string;
  title: string;
  action: string;
} {
  const { readError, freeBytes, reserveBytes, diskPaused, usedBytes, limitBytes, unmeasuredCrops } = input;
  const lowDisk = freeBytes != null && (diskPaused || freeBytes < reserveBytes);
  const unknown = Boolean(readError) || freeBytes == null || unmeasuredCrops > 0;
  const full = usedBytes != null && limitBytes != null && usedBytes >= limitBytes;
  if (!readError && lowDisk && freeBytes != null) {
    return {
      key: "disk",
      limitingResource: "Server storage (free disk below reserve)",
      title: "Indexing paused for low disk space",
      action: "Free space on the server drive or lower retained data to meet the reserve.",
    };
  }
  if (unknown) {
    return {
      key: "unknown",
      limitingResource: "Unconfirmed capacity reading",
      title: "Storage capacity unconfirmed",
      action: readError || (freeBytes == null
        ? "Check the drive connection and refresh storage readings."
        : "Some preview images are still awaiting measurement; treat site usage as a lower bound."),
    };
  }
  if (full) {
    return {
      key: "site",
      limitingResource: "Search storage limit (site allowance reached)",
      title: usedBytes === limitBytes
        ? "Search data has reached the site budget"
        : "Search data exceeds the site budget",
      action: "Preview eligible cleanup or raise the allowance under How long to keep search data.",
    };
  }
  return {
    key: "healthy",
    limitingResource: "None — space available",
    title: "Space available for indexing",
    action: "The site is within its search storage limit and the server disk meets its reserve.",
  };
}


export function formatSearchablePercent(
  ready: number,
  eligible: number,
  complete = true,
): string {
  if (!(eligible > 0) || ready <= 0) return "0% searchable";
  if (ready >= eligible) return complete ? "100% searchable" : "99% searchable";
  const pct = Math.floor((100 * ready) / eligible + 1e-9);
  return pct < 1 ? "<1% searchable" : `${Math.min(99, pct)}% searchable`;
}

export function formatSiteDateTimeWithMs(
  value: string | number | Date | null | undefined,
  timeZone: string,
): string {
  const base = formatSiteDateTime(value, timeZone, { seconds: true, zoneName: true });
  if (base === "Unknown time") return base;
  const date = value instanceof Date ? value : new Date(value!);
  const ms = date.getUTCMilliseconds();
  if (!ms) return base;
  const pad = String(ms).padStart(3, "0");
  return base.replace(/(\d{1,2}:\d{2}:\d{2})(\s+[AP]M)/i, `$1.${pad}$2`);
}
