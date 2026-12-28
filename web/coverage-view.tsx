import { useMemo, useState } from "react";
import { Watch } from "./archive";
import { coverageIntervals, coverageLabels, minuteOnDay, type ArchiveDay, type CoverageKind } from "./archive-coverage";
import "./coverage-view.css";

type Camera = { id: string; name: string; location_id: string | null };
type Location = { id: string; name: string };
const legend: Array<{ kind: CoverageKind; description: string }> = [
  { kind: "ready", description: "Play footage or use it for person search" },
  { kind: "recorded", description: "Playback is ready. Search indexing is incomplete" },
  { kind: "unavailable", description: "Check the recording source" },
  { kind: "gap", description: "No footage was catalogued" },
];

function duration(ms: number) {
  const seconds = Math.max(1, Math.round(ms / 1000));
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds % 3600 / 60);
  return hours ? `${hours}h ${minutes}m` : minutes ? `${minutes}m ${seconds % 60}s` : `${seconds}s`;
}

export function CoverageView({ day, site, zone, cameras, locations, setDate }: {
  day: ArchiveDay;
  site: string;
  zone: string;
  cameras: Camera[];
  locations: Location[];
  setDate: (day: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [location, setLocation] = useState("");
  const [filter, setFilter] = useState<"all" | "ready" | "recorded" | "unavailable">("all");
  const [fullDay, setFullDay] = useState(false);
  const [minute, setMinute] = useState("");
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const start = Date.parse(day.start), end = Date.parse(day.end);
  const first = day.recordings.reduce((value, clip) => Math.min(value, Date.parse(clip.start)), end);
  const last = day.recordings.reduce((value, clip) => Math.max(value, Date.parse(clip.end)), start);
  const hasRecordings = first < last;
  const minuteAt = useMemo(() => minute ? minuteOnDay(day, minute, zone) : null,
    [day.start, day.end, minute, zone]);
  const from = minuteAt ?? (fullDay || !hasRecordings ? start : Math.max(start, first));
  const to = minuteAt !== null ? Math.min(end, minuteAt + 60_000)
    : fullDay || !hasRecordings ? end : Math.min(end, last);
  const formatter = useMemo(() => new Intl.DateTimeFormat("en-GB", {
    timeZone: zone, hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
  }), [zone]);
  const time = (value: number) => value === end ? "Midnight next day" : formatter.format(value);

  const rows = useMemo(() => {
    const byCamera = new Map<string, ArchiveDay["recordings"]>();
    for (const clip of day.recordings) {
      const list = byCamera.get(clip.camera) ?? [];
      list.push(clip);
      byCamera.set(clip.camera, list);
    }
    const placeNames = new Map(locations.map(item => [item.id, item.name]));
    return cameras.map(camera => {
      const intervals = coverageIntervals(byCamera.get(camera.id) ?? [], from, to);
      const totals = { ready: 0, recorded: 0, unavailable: 0, gap: 0 };
      for (const interval of intervals) totals[interval.kind] += interval.end - interval.start;
      return { camera, intervals, totals, place: placeNames.get(camera.location_id ?? "") };
    });
  }, [cameras, day.recordings, from, locations, to]);
  const searchable = rows.filter(row => row.totals.ready > 0).length;
  const playable = rows.filter(row => row.totals.ready + row.totals.recorded > 0).length;
  const waiting = rows.filter(row => row.totals.recorded > 0).length;
  const list = rows.filter(({ camera, totals }) =>
    camera.name.toLowerCase().includes(query.trim().toLowerCase()) &&
    (!location || (camera.location_id ?? "unassigned") === location) &&
    (filter === "all" || totals[filter] > 0));
  const canReset = !!(query || location || filter !== "all" || minute);
  const reset = () => { setQuery(""); setLocation(""); setFilter("all"); setMinute(""); };

  return <>
    <section className="coverage-overview" aria-label="Coverage overview">
      <div className="coverage-date">
        <label>Recording date
          <input type="date" aria-label="Archive day" value={day.day}
            onChange={event => { if (event.target.value) setDate(event.target.value); }} />
        </label>
        <button type="button" onClick={() => setDate("")}>Latest date</button>
        <span>Times shown in {zone}</span>
      </div>
      <dl className="coverage-counts">
        <div><dt>Can watch</dt><dd>{playable} of {rows.length}</dd></div>
        <div><dt>Can search</dt><dd>{searchable} of {rows.length}</dd></div>
        <div><dt>Need indexing</dt><dd>{waiting} of {rows.length}</dd></div>
      </dl>
      <div className="coverage-overview-note">
        <p>{minuteAt !== null ? "Counts reflect the selected minute." : "Some cameras are searchable for part of the day."}</p>
        {waiting > 0 && <a href={`/registry?site=${site}#indexing`}>Check indexing</a>}
      </div>
    </section>
    <section className="coverage-browser" aria-label="Camera coverage">
      <div className="coverage-controls">
        <label>Find a camera
          <input type="search" placeholder="Camera name" aria-label="Filter cameras" value={query}
            onChange={event => setQuery(event.target.value)} />
        </label>
      </div>
      <details className="coverage-time-filter">
        <summary>More filters</summary>
        <div className="coverage-controls">
        <label>Location
          <select aria-label="Filter by location" value={location} onChange={event => setLocation(event.target.value)}>
            <option value="">All locations</option>
            <option value="unassigned">Location unassigned</option>
            {locations.map(place => <option key={place.id} value={place.id}>{place.name}</option>)}
          </select>
        </label>
        <label>Footage status
          <select value={filter} onChange={event => setFilter(event.target.value as typeof filter)}>
            <option value="all">All statuses</option>
            <option value="ready">Has searchable footage</option>
            <option value="recorded">Has watch-only footage</option>
            <option value="unavailable">Has unavailable recordings</option>
          </select>
        </label>
        <label>Minute to check <input type="time" aria-label="Filter by minute" value={minute}
          onChange={event => setMinute(event.target.value)} /></label>
        </div>
        {minute && minuteAt === null && <p role="status">This minute does not occur on the selected date. Choose another time.</p>}
      </details>
      {canReset && <button type="button" className="coverage-clear" onClick={reset}>Clear filters</button>}
      {!hasRecordings && <p className="notice">No recordings for this date. Choose another date or check the recording folders in <a href={`/registry?site=${site}`}>Setup</a>.</p>}
      {!list.length && <p>{rows.length ? "No cameras match these filters." : "Connect a recording folder in Setup to see cameras here."}</p>}
      {list.length > 0 && <>
        <div className="coverage-range">
          <div>
            <h2>{list.length} {list.length === 1 ? "camera" : "cameras"} shown</h2>
            <p>{minuteAt !== null ? "Selected minute" : hasRecordings && !fullDay ? "Recorded hours" : "Full day"} &middot; {time(from)} to {time(to)}</p>
          </div>
          {minuteAt !== null ? <button type="button" onClick={() => setMinute("")}>Clear time filter</button>
            : hasRecordings && (first > start || last < end) && <button type="button" onClick={() => setFullDay(!fullDay)}>
            {fullDay ? "Show recorded hours" : "Show full day"}
          </button>}
        </div>
        <ul className="coverage-legend" aria-label="Coverage legend">
          {legend.map(({ kind, description }) => <li key={kind}>
            <strong><i className={`coverage-${kind}`} aria-hidden="true" />{coverageLabels[kind]}</strong>
            <small>{description}</small>
          </li>)}
        </ul>
        <p>Open a camera to see exact times, play a clip or start a search.</p>
        <div className="timeline coverage-rows">
          {list.map(({ camera, place, intervals, totals }) => (
            <details key={camera.id} className="panel coverage-camera" open={!!expanded[camera.id]}
              onToggle={event => {
                const open = event.currentTarget.open;
                if (open !== !!expanded[camera.id]) setExpanded(old => ({...old, [camera.id]: open}));
              }}>
              <summary>
                <span className="coverage-camera-heading">
                  <strong>{camera.name}</strong>
                  <small>{place ?? "Location unassigned"}</small>
                </span>
                <span className="coverage-camera-totals">
                  {totals.ready > 0 && <span>{duration(totals.ready)} searchable</span>}
                  {totals.recorded > 0 && <span>{duration(totals.recorded)} watch only</span>}
                  {totals.unavailable > 0 && <span>{duration(totals.unavailable)} unavailable</span>}
                  {!totals.ready && !totals.recorded && !totals.unavailable && <span>No recording</span>}
                </span>
                <span className="coverage-bar" aria-hidden="true">
                  {intervals.map(interval => <i key={interval.start} className={`coverage-${interval.kind}`}
                    style={{ width: `${(interval.end - interval.start) / (to - from) * 100}%` }} />)}
                </span>
              </summary>
              {expanded[camera.id] && <ul className="coverage-intervals">
                {intervals.map(({ start, end, kind, clip, explanation }) => {
                  const startsAt = new Date(start).toISOString(), endsAt = new Date(end).toISOString();
                  const params = new URLSearchParams({ site, camera: camera.id, start: startsAt, end: endsAt });
                  return <li key={start}>
                    <div>
                      <strong>{time(start)} to {time(end)}</strong>
                      <span>{coverageLabels[kind]}</span>
                      {kind === "unavailable" && explanation && <small>{explanation}</small>}
                      {kind === "recorded" && explanation === "Failed" && <small>Indexing needs attention.</small>}
                      {kind === "recorded" && explanation === "Processing" && <small>Indexing in progress.</small>}
                    </div>
                    <div className="coverage-interval-actions">
                      {clip && <Watch site={site} id={clip.id} start={clip.start} end={clip.end}
                        at={startsAt} zone={zone} label={camera.name} />}
                      {kind === "ready" && <a className="watch" href={`/investigate?${params}`}>Search this interval</a>}
                    </div>
                  </li>;
                })}
              </ul>}
            </details>
          ))}
        </div>
      </>}
    </section>
  </>;
}
