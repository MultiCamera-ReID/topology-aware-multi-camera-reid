import { RecordingPicker } from "./recording-picker";
import { useEffect, useState } from "react";
import { ArrowRight, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { Evidence, useData, type Directory } from "./evidence";
import { get, runs } from "./recordings";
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
  camera,
  open,
}: {
  id: string;
  group: Group;
  camera: number;
  open: (s: Selection) => void;
}) {
  const { data, failed, retry } = useData<{ crops: Crop[] }>(
    id + "/identities/" + encodeURIComponent(group.identity),
  );
  const [index, advance] = useState(0);
  const crop = data?.crops
    .filter(
      (c) =>
        camera < 0 ||
        group.tracks.some((t) => t.key === c.key && t.camera === camera),
    )
    .sort((a, b) => (b.quality ?? 0) - (a.quality ?? 0))[index];
  const track =
    group.tracks.find((t) => t.key === crop?.key) ??
    group.tracks.find((t) => t.camera === camera) ??
    group.tracks[0];
  const cameras = [...new Set(group.tracks.map((t) => t.camera))].sort();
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
        ) : track.exclusion === "no_eligible_crop" ? (
          "No eligible image · View track"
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
          {cameras.length} camera{cameras.length === 1 ? "" : "s"} ·{" "}
          {group.tracks.length} track{group.tracks.length === 1 ? "" : "s"}
        </p>
        <p>CAM {cameras.map((n) => String(n).padStart(2, "0")).join(", ")}</p>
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
  sources,
}: {
  id: string;
  number: number | null;
  clear: () => void;
  sources: Run["payload"]["sources"];
}) {
  const directory = useData<Directory>(id + "/people");
  const [groups, set] = useState<Group[]>();
  const [failed, error] = useState(false);
  const [attempt, retry] = useState(0);
  const [page, turn] = useState(0);
  const [include, includeAll] = useState(false);
  const [camera, pick] = useState(-1);
  const [count, limit] = useState(0);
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
  const coverage = (g: Group) => new Set(g.tracks.map((t) => t.camera)).size;
  const indexed = groups.filter((g) => g.tracks.some((t) => !t.exclusion));
  const pool = include ? groups : indexed;
  const matches =
    number !== null
      ? groups.filter((g) => g.number === number)
      : pool.filter(
          (g) =>
            (!count || coverage(g) === count) &&
            (camera < 0 ||
              g.tracks.some(
                (t) => t.camera === camera && (include || !t.exclusion),
              )),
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
      {number === null && groups.length > indexed.length && (
        <label className="pv-check">
          <input
            type="checkbox"
            checked={include}
            onChange={(e) => {
              includeAll(e.target.checked);
              limit(0);
              turn(0);
            }}
          />
          Include IDs without images ({groups.length - indexed.length})
        </label>
      )}
      {number === null && pool.length > 0 && (
        <div className="det-filters">
          <label>
            Camera
            <select
              value={camera}
              onChange={(e) => {
                pick(+e.target.value);
                turn(0);
              }}
            >
              <option value={-1}>All cameras</option>
              {sources.map((s) => (
                <option key={s.camera} value={s.camera}>
                  Camera {String(s.camera).padStart(2, "0")} ·{" "}
                  {
                    pool.filter((g) =>
                      g.tracks.some(
                        (t) =>
                          t.camera === s.camera && (include || !t.exclusion),
                      ),
                    ).length
                  }{" "}
                  people
                </option>
              ))}
            </select>
          </label>
          <label>
            Seen on
            <select
              value={count}
              onChange={(e) => {
                limit(+e.target.value);
                turn(0);
              }}
            >
              <option value={0}>Any number of cameras</option>
              {[...new Set(pool.map(coverage))].sort().map((n) => (
                <option key={n} value={n}>
                  {n} {n === 1 ? "camera" : "cameras"}
                </option>
              ))}
            </select>
          </label>
          {(count > 0 || camera >= 0) && (
            <button
              className="pv-secondary"
              onClick={() => {
                pick(-1);
                limit(0);
                turn(0);
              }}
            >
              Clear filters
            </button>
          )}
        </div>
      )}
      <p role="status">
        {number === null
          ? matches.length +
            (include ? " people shown · " : " indexed people · ") +
            groups.length +
            " predicted IDs in this recording"
          : matches.length
            ? "Showing Person " + number
            : "Person " + number + " was not found in this recording."}
      </p>
      {!matches.length && number === null && (
        <p>
          {pool.length
            ? "No people match these camera filters."
            : "No indexed people. Select another recording or enter a known ID."}
        </p>
      )}
      <div className="pv-gallery">
        {matches
          .slice(current * pageSize, (current + 1) * pageSize)
          .map((g) => (
            <Card
              id={id}
              key={g.number}
              camera={number === null ? camera : -1}
              group={g}
              open={open}
            />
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
          <div>
            <strong>Recording</strong>
            <RecordingPicker
              search
              list={list}
              run={chosen}
              choose={(id) => location.assign("/search?run=" + id)}
            />
          </div>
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
      <Results
        key={chosen.id}
        id={chosen.id}
        number={number}
        clear={clear}
        sources={chosen.payload.sources}
      />
    </div>
  );
}
