import { useEffect, useState } from "react";
import { ArrowRight, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { Evidence, useData, type Directory } from "./evidence";
import { get, runName, runs } from "./recordings";
import type { Run } from "./src";

type Track = {
  key: string;
  identity: string;
  camera: number;
  exclusion: string | null;
};
type Group = { number: number; identity: string; tracks: Track[] };
type Crop = { key: string; frame: number; quality?: number };
type Selection = {
  track: string;
  identity: string;
  camera: number;
  exclusion: string | null;
  frame?: number;
};
const pageSize = 12;

function Card({
  id,
  group,
  open,
}: {
  id: string;
  group: Group;
  open: (s: Selection) => void;
}) {
  const { data, failed, retry } = useData<{ crops: Crop[] }>(
    id + "/identities/" + encodeURIComponent(group.identity),
  );
  const [index, advance] = useState(0);
  const crop = data?.crops
    .slice()
    .sort((a, b) => (b.quality ?? 0) - (a.quality ?? 0))[index];
  const track =
    group.tracks.find((t) => t.key === crop?.key) ?? group.tracks[0];
  const cameras = new Set(group.tracks.map((t) => t.camera)).size;
  return (
    <button
      className="pv-card"
      onClick={() =>
        failed
          ? retry()
          : open({ ...track, track: track.key, frame: crop?.frame })
      }
    >
      <span className="det-photo">
        {failed ? (
          "Image unavailable · Retry"
        ) : !data ? (
          "Loading…"
        ) : crop ? (
          <img
            key={index}
            loading="lazy"
            alt={"Recorded detection of Person " + group.number}
            src={
              "/v1/runs/" +
              id +
              "/crops/" +
              encodeURIComponent(crop.key) +
              "/" +
              crop.frame
            }
            onError={() => advance((n) => n + 1)}
          />
        ) : (
          "No saved image"
        )}
      </span>
      <div>
        <strong>
          Person {group.number}
          <ArrowRight />
        </strong>
        <p>
          {cameras} camera{cameras === 1 ? "" : "s"} · {group.tracks.length}{" "}
          track{group.tracks.length === 1 ? "" : "s"}
        </p>
        {data && (
          <small>
            {data.crops.length} saved image{data.crops.length === 1 ? "" : "s"}
          </small>
        )}
      </div>
    </button>
  );
}

function Results({
  id,
  number,
  clear,
}: {
  id: string;
  number: number | null;
  clear: () => void;
}) {
  const directory = useData<Directory>(id + "/people");
  const [groups, set] = useState<Group[]>();
  const [failed, error] = useState(false);
  const [attempt, retry] = useState(0);
  const [page, turn] = useState(0);
  const [selected, open] = useState<Selection>();
  useEffect(() => {
    const people = directory.data;
    if (!people) return;
    let active = true;
    async function load(people: Directory) {
      const byNumber = new Map<number, Group>();
      for (let offset = 0; active; offset += 100) {
        const tracks = await get<Track>(
          "runs/" + id + "/tracks?limit=100&offset=" + offset,
        );
        if (!active) return;
        for (const t of tracks) {
          const alias = people[t.key]?.number;
          if (!alias) continue;
          const group = byNumber.get(alias) ?? {
            number: alias,
            identity: t.identity,
            tracks: [] as Track[],
          };
          group.tracks.push(t);
          byNumber.set(alias, group);
        }
        if (tracks.length < 100) break;
      }
      if (active)
        set([...byNumber.values()].sort((a, b) => a.number - b.number));
    }
    load(people).catch(() => {
      if (active) error(true);
    });
    return () => {
      active = false;
    };
  }, [id, directory.data, attempt]);
  useEffect(() => turn(0), [number]);
  if (failed || directory.failed)
    return (
      <button
        className="pv-secondary"
        onClick={() => {
          error(false);
          directory.retry();
          retry((n) => n + 1);
        }}
      >
        Could not load detections · Retry
      </button>
    );
  if (!groups || !directory.data)
    return <p role="status">Loading recorded people…</p>;
  const matches = groups.filter((g) =>
    number === null ? g.tracks.some((t) => !t.exclusion) : g.number === number,
  );
  const current = number === null ? page : 0;
  const pages = Math.ceil(matches.length / pageSize);
  const pager = pages > 1 && (
    <div className="pv-row">
      <button
        className="pv-secondary"
        disabled={current === 0}
        aria-label="Previous people"
        onClick={() => turn(current - 1)}
      >
        <ChevronLeft />
      </button>
      <span>
        {current + 1} / {pages}
      </span>
      <button
        className="pv-secondary"
        disabled={current + 1 >= pages}
        aria-label="Next people"
        onClick={() => turn(current + 1)}
      >
        <ChevronRight />
      </button>
    </div>
  );
  return (
    <section className="pv-stack">
      <div className="pv-row">
        <h2>Detected people</h2>
        {number !== null ? (
          <button className="pv-secondary" onClick={clear}>
            Show all
          </button>
        ) : (
          pager
        )}
      </div>
      <p role="status">
        {number === null
          ? matches.length +
            " indexed people · " +
            groups.length +
            " predicted IDs in this recording"
          : matches.length
            ? "Showing Person " + number
            : "Person " + number + " was not found in this recording."}
      </p>
      {!matches.length && number === null && (
        <p>No indexed people. Select another recording or enter a known ID.</p>
      )}
      <div className="pv-gallery">
        {matches
          .slice(current * pageSize, (current + 1) * pageSize)
          .map((g) => (
            <Card id={id} key={g.number} group={g} open={open} />
          ))}
      </div>
      {selected && (
        <Evidence
          run={id}
          row={selected}
          people={directory.data}
          close={() => open(undefined)}
        />
      )}
    </section>
  );
}

export function Detections({ requested }: { requested: string | null }) {
  const [list, update] = useState<Run[]>();
  const [failed, fail] = useState(false);
  const [value, enter] = useState("");
  const [number, find] = useState<number | null>(null);
  useEffect(() => {
    runs()
      .then((data) => update(data.filter((r) => r.status === "completed")))
      .catch(() => fail(true));
  }, []);
  if (failed)
    return (
      <button onClick={() => location.reload()}>
        Unable to load recordings · Retry
      </button>
    );
  if (!list) return <p>Loading recordings…</p>;
  const chosen =
    list.find((r) => r.id === requested) ??
    list.find((r) => r.payload.mode === "saved") ??
    list[0];
  if (!chosen)
    return (
      <p>
        No completed recordings. <a href="/">Return to cameras</a>
      </p>
    );
  const clear = () => {
    enter("");
    find(null);
  };
  return (
    <div className="pv-columns">
      <aside className="pv-stack">
        <form
          className="pv-panel"
          onSubmit={(e) => {
            e.preventDefault();
            find(value ? Number(value) : null);
          }}
        >
          <h2>Find a person</h2>
          <label>
            Recording
            <select
              value={chosen.id}
              onChange={(e) => location.assign("/search?run=" + e.target.value)}
            >
              {list.map((r) => (
                <option key={r.id} value={r.id}>
                  {runName(r)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Person number
            <input
              type="number"
              inputMode="numeric"
              min="1"
              step="1"
              max="9007199254740991"
              placeholder="Enter ID"
              value={value}
              onChange={(e) => enter(e.target.value)}
            />
          </label>
          <small>
            Use the Person ID shown on the camera overlay. Numbers apply only to
            this recording.
          </small>
          <button type="submit" className="solid">
            <Search />
            Search people
          </button>
        </form>
        <a className="pv-secondary" href={"/search?demo=1&run=" + chosen.id}>
          Preview text and image search <ArrowRight />
        </a>
      </aside>
      <Results key={chosen.id} id={chosen.id} number={number} clear={clear} />
    </div>
  );
}
