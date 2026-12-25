import {
  DescriptionQuery,
  type SemanticResult,
  type Anchor,
} from "./description-query";
import { ImageQuery, type Scores } from "./image-query";
import { RecordingPicker } from "./recording-picker";
import { LockedBar, useRecording, useLock } from "./person-lock";
import { useEffect, useState } from "react";
import { ArrowRight, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { Evidence, useData, type Directory } from "./evidence";
import { get, runs } from "./recordings";
import type { Run } from "./src";

type Track = {
  start_us: number | null;
  end_us: number | null;
  key: string;
  identity: string;
  camera: number;
  exclusion: string | null;
};
type Group = {
  number: number;
  identity: string;
  tracks: Track[];
  score?: number;
  best?: string;
  accepted?: boolean;
  route?: boolean;
};
type Crop = {
  key: string;
  frame: number;
  quality?: number;
  visibility?: number;
};
type Selection = {
  track: string;
  identity: string;
  camera: number;
  exclusion: string | null;
  frame?: number;
};
const pageSize = 12;
const cutoff = 0.8;

function span(tracks: Track[]) {
  const starts = tracks.flatMap((t) =>
    t.start_us == null ? [] : [t.start_us],
  );
  const ends = tracks.flatMap((t) => (t.end_us == null ? [] : [t.end_us]));
  const seconds = (us: number) => (us / 1e6).toFixed(2) + " s";
  return starts.length && ends.length
    ? seconds(Math.min(...starts)) + " to " + seconds(Math.max(...ends))
    : "Time unavailable";
}

function Card({
  id,
  group,
  scores,
  semantic,
  image,
  open,
}: {
  id: string;
  group: Group;
  scores?: Scores;
  semantic?: SemanticResult;
  image?: Scores;
  open: (s: Selection) => void;
}) {
  const locked = useLock(id)?.identity === group.identity;
  const { data, failed, retry } = useData<{ crops: Crop[] }>(
    id + "/gallery/" + encodeURIComponent(group.identity),
  );
  const [index, advance] = useState(0);
  const hit = group.best && semantic?.matches[group.best];
  const rank = (c: Crop) =>
    semantic
      ? (c.key === group.best ? 2 : 0) +
        (semantic.matches[c.key]?.frame === c.frame ? 1 : 0) +
        (scores?.[c.key] ?? 0) * 0.1
      : (scores?.[c.key] ?? 0) + 0.08 * (c.quality ?? 0) * (c.visibility ?? 1);
  const crop = data?.crops
    .filter((c) => group.tracks.some((t) => t.key === c.key))
    .sort((a, b) => rank(b) - rank(a))[index];
  const track =
    group.tracks.find((t) => t.key === crop?.key) ?? group.tracks[0];
  const cameras = [...new Set(group.tracks.map((t) => t.camera))].sort();
  return (
    <button
      className={locked ? "pv-card lockedCard" : "pv-card"}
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
          {locked && " · Locked"}
          <ArrowRight />
        </strong>
        <p>
          {cameras.length} camera{cameras.length === 1 ? "" : "s"} ·{" "}
          {group.tracks.length} sighting{group.tracks.length === 1 ? "" : "s"}
        </p>
        <p>CAM {cameras.map((n) => String(n).padStart(2, "0")).join(", ")}</p>
        <p>{span(group.tracks)}</p>
        {hit && semantic ? (
          <>
            <p>Text cosine {hit.text.toFixed(3)}</p>
            {semantic.combined && image && group.best && (
              <p>
                Image cosine {image[group.best].toFixed(3)} / Combined score{" "}
                {hit.score.toFixed(3)}
              </p>
            )}
            {hit.route && <small>Route timing supported</small>}
            {!hit.accepted && <small>Lower-ranked candidate</small>}
          </>
        ) : (
          group.score !== undefined && (
            <p>Best cosine {group.score.toFixed(3)}</p>
          )
        )}
        {data && (
          <small>
            {data.crops.length} total saved image
            {data.crops.length === 1 ? "" : "s"}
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
  scores,
  semantic,
  image,
  setAnchor,
  sources,
}: {
  id: string;
  number: number | null;
  clear: () => void;
  scores?: Scores;
  semantic?: SemanticResult;
  image?: Scores;
  setAnchor: (a: Anchor) => void;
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
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [lower, showLower] = useState(false);
  const [useRoutes, setRoutes] = useState(true);
  const [selected, open] = useState<Selection>();
  useEffect(() => {
    const restore = () =>
      open(history.state?.storyRun === id ? history.state.story : undefined);
    window.addEventListener("popstate", restore);
    return () => window.removeEventListener("popstate", restore);
  }, [id]);
  function inspect(story: Selection) {
    history.pushState(
      { storyRun: id, story },
      "",
      location.pathname +
        location.search +
        "#person-" +
        directory.data?.[story.track].number,
    );
    open(story);
  }
  function close() {
    if (history.state?.storyRun === id) history.back();
    else open(undefined);
  }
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
  useEffect(() => {
    turn(0);
    showLower(false);
  }, [number, scores, camera, count, from, to, include]);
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
  const invalidRange = !!from && !!to && Number(from) > Number(to);
  const ranked: Group[] = [];
  for (const g of invalidRange ? [] : pool) {
    if (count && coverage(g) !== count) continue;
    const tracks = g.tracks.filter(
      (t) =>
        (camera < 0 || t.camera === camera) &&
        (!from || (t.end_us != null && t.end_us >= Number(from) * 1e6)) &&
        (!to || (t.start_us != null && t.start_us <= Number(to) * 1e6)) &&
        (scores ? scores[t.key] !== undefined : include || !t.exclusion),
    );
    if (!tracks.length) continue;
    const ordered = scores
      ? [...tracks].sort((a, b) => {
          const first = semantic?.matches[a.key],
            second = semantic?.matches[b.key];
          return (
            Number(!!second?.accepted) - Number(!!first?.accepted) ||
            scores[b.key] - scores[a.key]
          );
        })
      : tracks;
    const best = ordered[0].key;
    const hit = semantic?.matches[best];
    ranked.push({
      ...g,
      tracks,
      score: scores?.[best],
      best,
      accepted: hit?.accepted,
      route: hit?.route,
    });
  }
  if (scores)
    ranked.sort((a, b) => {
      const priority = (g: Group) =>
        g.score! + (useRoutes && g.route ? 0.003 : 0);
      return (
        Number(!!b.accepted) - Number(!!a.accepted) || priority(b) - priority(a)
      );
    });
  const strong = ranked.filter((g) =>
    semantic ? g.accepted : g.score! >= cutoff,
  );
  const matches =
    number !== null
      ? groups.filter((g) => g.number === number)
      : scores && !lower
        ? strong
        : ranked;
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
      {!scores && number === null && groups.length > indexed.length && (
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
          <label>
            From (seconds)
            <input
              type="number"
              step="any"
              value={from}
              onChange={(e) => setFrom(e.target.value)}
            />
          </label>
          <label>
            To (seconds)
            <input
              type="number"
              step="any"
              value={to}
              onChange={(e) => setTo(e.target.value)}
            />
          </label>
          {(count > 0 || camera >= 0 || from || to) && (
            <button
              className="pv-secondary"
              onClick={() => {
                setFrom("");
                setTo("");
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
      {number === null && invalidRange && (
        <p role="alert">End time must follow start time.</p>
      )}
      {number === null && !invalidRange && scores && (
        <>
          <p>
            {!strong.length && <strong>No confident match. </strong>}
            {semantic ? (
              <>
                <b>
                  {semantic.combined ? "Image + text" : "Text"}:{" "}
                  {semantic.description}
                </b>
                {semantic.anchor && (
                  <>
                    {" "}
                    / Anchor camera {semantic.anchor.camera} at{" "}
                    {semantic.anchor.seconds} s
                  </>
                )}
                <br />
                Provisional text cutoff {semantic.threshold.toFixed(3)}
                {semantic.combined ? " plus image and combined evidence" : ""}.
                {semantic.anchor &&
                  !ranked.some((g) => g.route) &&
                  " No supporting route found. Using appearance."}
              </>
            ) : (
              <>Provisional cosine cutoff {cutoff.toFixed(2)}.</>
            )}{" "}
            Identity confidence unavailable.
          </p>
          {semantic?.anchor && (
            <label className="pv-check">
              <input
                type="checkbox"
                checked={useRoutes}
                onChange={(e) => {
                  setRoutes(e.target.checked);
                  turn(0);
                }}
              />
              Use map timing · supported routes add 0.003 to the ranking score
              within each result band. All candidates remain available.
            </label>
          )}
          {ranked.length > strong.length && (
            <label className="pv-check">
              <input
                type="checkbox"
                checked={lower}
                onChange={(e) => {
                  showLower(e.target.checked);
                  turn(0);
                }}
              />
              Show lower-ranked results ({ranked.length - strong.length})
            </label>
          )}
        </>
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
      {!scores && !matches.length && number === null && (
        <p>
          {pool.length
            ? "No people match these filters."
            : "No indexed people. Select another recording or enter a known ID."}
        </p>
      )}
      <div className="pv-gallery">
        {matches
          .slice(current * pageSize, (current + 1) * pageSize)
          .map((g) => (
            <Card
              id={id}
              key={g.number + ":" + g.tracks.map((t) => t.key).join(",")}
              semantic={semantic}
              image={image}
              scores={scores}
              group={g}
              open={inspect}
            />
          ))}
      </div>
      {selected && (
        <Evidence
          run={id}
          row={selected}
          people={directory.data}
          anchor={(camera, seconds) => {
            close();
            setAnchor({ camera, seconds: String(seconds) });
            requestAnimationFrame(() =>
              document.getElementById("person-description")?.focus(),
            );
          }}
          close={close}
        />
      )}
    </section>
  );
}

export function Detections({ requested }: { requested: string | null }) {
  const [list, update] = useState<Run[]>();
  const [failed, fail] = useState(false);
  const [scores, setScores] = useState<Scores>();
  const [semantic, setSemantic] = useState<SemanticResult>();
  const [anchor, setAnchor] = useState<Anchor>();
  const [revision, reset] = useState(0);
  const [value, enter] = useState("");
  const [number, find] = useState<number | null>(null);
  const chosen =
    list?.find((r) => r.id === requested) ??
    list?.find((r) => r.payload.mode === "saved") ??
    list?.[0];
  useRecording(chosen?.id);
  useEffect(() => {
    if (chosen && !requested) {
      const url = new URL(location.href);
      url.searchParams.set("run", chosen.id);
      history.replaceState(history.state, "", url);
    }
  }, [chosen, requested]);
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
        <LockedBar run={chosen.id} />
        <form
          className="pv-panel"
          onSubmit={(e) => {
            e.preventDefault();
            setScores(undefined);
            setSemantic(undefined);
            setAnchor(undefined);
            reset((n) => n + 1);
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
        <DescriptionQuery
          key={"description" + revision}
          run={chosen}
          image={scores}
          anchor={anchor}
          setAnchor={setAnchor}
          active={!!semantic}
          update={(data) => {
            clear();
            setSemantic(data);
          }}
        />
        <ImageQuery
          key={revision}
          id={chosen.id}
          update={(result) => {
            clear();
            setSemantic(undefined);
            setScores(result);
          }}
        />
        <a className="pv-secondary" href={"/search?demo=1&run=" + chosen.id}>
          Open illustrative demo <ArrowRight />
        </a>
      </aside>
      <Results
        key={chosen.id}
        id={chosen.id}
        scores={semantic?.scores ?? scores}
        semantic={semantic}
        image={scores}
        setAnchor={setAnchor}
        number={number}
        clear={clear}
        sources={chosen.payload.sources}
      />
    </div>
  );
}
