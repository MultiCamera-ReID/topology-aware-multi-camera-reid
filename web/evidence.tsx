import { MatchReview } from "./match-review";
import { useState, useEffect, useRef } from "react";
import {
  ArrowLeft,
  Scan,
  UserRound,
  Camera,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import "./evidence.css";
import { LockAction, useLock } from "./person-lock";
import { Story } from "./story";

export type Observation = {
  track: string;
  identity: string;
  camera: number;
  frame: number;
  timestamp_us: number | null;
  exclusion: string | null;
  width: number;
  height: number;
  detection: { box: number[]; confidence: number };
};
export type Directory = Record<string, { number: number; camera: number }>;
export type Visit = {
  alternatives?: {
    other: string;
    score: number | null;
    action: string;
    reason: string;
  }[];
  key: string;
  camera: number;
  start: number | null;
  end: number | null;
  status: string;
};
type Crop = {
  key: string;
  frame: number;
  timestamp_us: number;
  quality?: number;
};
export type Journey = {
  identity: string;
  timeline: Visit[];
  crops: Crop[];
  links?: (Decision & { cosine?: number })[];
};
type Decision = {
  a: string;
  b: string;
  variants: Record<string, [number | null, string, string]>;
};
type Ranking = { appearance: Decision[]; combined: Decision[] };
const camera = (id: number) => "Camera " + String(id).padStart(2, "0");
const human = (value: string) => value.replaceAll("_", " ");
const stamp = (value: number | null) =>
  value == null ? "Time unavailable" : value.toFixed(3) + " s";
const colour = (n: number) => "hsl(" + ((n * 137.508) % 360) + " 90% 68%)";

export function useData<T>(path: string) {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<{
    path: string;
    data?: T;
    failed?: boolean;
  }>();
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    fetch("/v1/runs/" + path, {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(15000)]),
      cache: "no-store",
    })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((data) => {
        if (!controller.signal.aborted) setState({ path, data });
      })
      .catch(() => {
        if (!controller.signal.aborted) setState({ path, failed: true });
      });
    return () => controller.abort();
  }, [path, attempt]);
  return {
    data: state?.path === path ? state.data : undefined,
    failed: state?.path === path && state.failed,
    retry: () => {
      setState(undefined);
      setAttempt(attempt + 1);
    },
  };
}

export function usePeople(
  run: string,
  frame: number | undefined,
  pause: () => void,
  live?: { data: Observation[]; failed: boolean; retry: () => void },
) {
  const directory = useData<Directory>(run + "/people");
  const locked = useLock(run);
  const sampled = useData<Observation[]>(
    live || frame === undefined ? "" : run + "/frame/" + frame,
  );
  const observations = live ?? sampled;
  const [enabled, toggle] = useState(true);
  const [selected, select] = useState<string>();
  const [open, setOpen] = useState(false);
  const rows =
    directory.data && observations.data
      ? observations.data.filter(
          (r) => (live || r.frame === frame) && directory.data![r.track],
        )
      : [];
  const people = directory.data ?? {};
  const active = rows.find((r) => r.track === selected);
  const inspect = (row: Observation) => {
    pause();
    select(row.track);
    history.pushState(
      { inspection: true, frame, run, selected: row.track },
      "",
      location.pathname +
        location.search +
        "#person-" +
        people[row.track].number,
    );
    setOpen(true);
  };
  useEffect(() => {
    function pop() {
      const state = history.state;
      const restore =
        state?.inspection && state.run === run && state.frame === frame;
      if (restore) select(state.selected);
      setOpen(Boolean(restore));
    }
    window.addEventListener("popstate", pop);
    return () => window.removeEventListener("popstate", pop);
  }, [run, frame]);
  return {
    locked,
    enabled,
    toggle,
    people,
    rows,
    selected,
    pause,
    inspect,
    failed: directory.failed || observations.failed,
    loading: !directory.data || !observations.data,
    retry: () => {
      directory.retry();
      observations.retry();
    },
    panel:
      open && active ? (
        <Evidence
          run={run}
          row={active}
          people={people}
          close={() => history.back()}
        />
      ) : null,
  };
}

type Model = ReturnType<typeof usePeople>;
export function Boxes({ model, cam }: { model: Model; cam: number }) {
  if (!model.enabled) return null;
  const area = (r: Observation) => {
    const [x, y, w, h] = r.detection.box;
    return (w - x) * (h - y);
  };
  return model.rows
    .filter((r) => r.camera === cam)
    .sort((a, b) => area(b) - area(a))
    .map((r) => {
      const [x, y, right, bottom] = r.detection.box;
      const n = model.people[r.track].number;
      const pinned = model.locked?.identity === r.identity;
      const current = model.locked
        ? pinned
        : model.selected !== undefined &&
          model.people[model.selected]?.number === n;
      return (
        <button
          key={r.track}
          type="button"
          className={pinned ? "box pinned" : "box"}
          tabIndex={-1}
          aria-label={"Inspect Person " + n + " in " + camera(cam)}
          aria-pressed={current}
          style={{
            left: (x / r.width) * 100 + "%",
            top: (y / r.height) * 100 + "%",
            width: ((right - x) / r.width) * 100 + "%",
            height: ((bottom - y) / r.height) * 100 + "%",
            color: colour(n),
          }}
          onClick={() => model.inspect(r)}
        >
          <span
            style={{
              background: colour(n),
              top: y / r.height < 0.12 ? "100%" : undefined,
              bottom: y / r.height < 0.12 ? "auto" : undefined,
              left: x / r.width > 0.73 ? "auto" : undefined,
              right: x / r.width > 0.73 ? 0 : undefined,
            }}
          >
            Person {n}
          </span>
        </button>
      );
    });
}

export function PeopleBar({
  model,
  cameras,
}: {
  model: Model;
  cameras: number[];
}) {
  const visible = model.rows
    .filter((r) => cameras.includes(r.camera))
    .sort(
      (a, b) =>
        a.camera - b.camera ||
        model.people[a.track].number - model.people[b.track].number,
    );
  const chosen = visible.find((r) => r.track === model.selected);
  return (
    <section className="peoplebar">
      <button
        aria-pressed={model.enabled}
        onClick={() => model.toggle(!model.enabled)}
      >
        <Scan />
        {model.enabled ? "Hide boxes" : "Show boxes"}
      </button>
      {model.failed ? (
        <button onClick={model.retry}>People unavailable · Retry</button>
      ) : (
        <label>
          <UserRound />
          <select
            aria-label="People in view"
            onFocus={model.pause}
            onPointerDown={model.pause}
            disabled={!visible.length}
            value=""
            onChange={(e) => {
              const row = visible.find((r) => r.track === e.target.value);
              if (row) model.inspect(row);
            }}
          >
            <option value="" disabled>
              {model.loading
                ? "Loading people…"
                : chosen
                  ? "Person " +
                    model.people[chosen.track].number +
                    " · " +
                    camera(chosen.camera)
                  : visible.length
                    ? visible.length + " sightings · Select person"
                    : "No people in view"}
            </option>
            {visible.map((r) => (
              <option key={r.track} value={r.track}>
                {camera(r.camera)} · Person {model.people[r.track].number}
              </option>
            ))}
          </select>
        </label>
      )}
      {chosen && (
        <button onClick={() => model.inspect(chosen)}>Review again</button>
      )}
    </section>
  );
}

function Photo({ run, crop }: { run: string; crop: Crop }) {
  const [missing, fail] = useState(false);
  return missing ? (
    <small>Crop unavailable</small>
  ) : (
    <img
      src={
        "/v1/runs/" +
        run +
        "/crops/" +
        encodeURIComponent(crop.key) +
        "/" +
        crop.frame
      }
      alt={"Frame " + crop.frame}
      title={"Frame " + crop.frame}
      onError={() => fail(true)}
    />
  );
}

function Results({
  items,
  people,
  track,
  mode,
}: {
  items: Decision[];
  people: Directory;
  track: string;
  mode: keyof Ranking;
}) {
  if (!items.length) return <p>No recorded candidates.</p>;
  return (
    <ol>
      {items.map((d) => {
        const other = d.a === track ? d.b : d.a;
        const candidate = people[other];
        const variant = d.variants[mode];
        if (!variant || !candidate) return null;
        const [score, reason, action] = variant;
        return (
          <li key={other}>
            <div>
              <b>Person {candidate.number}</b> · {camera(candidate.camera)}
              <small>
                {human(action)} · {human(reason)}
              </small>
            </div>
            <strong>{score == null ? "Filtered" : score.toFixed(3)}</strong>
          </li>
        );
      })}
    </ol>
  );
}

export function Evidence({
  run,
  row,
  people,
  close,
  anchor,
}: {
  run: string;
  row: Pick<Observation, "track" | "identity" | "camera" | "exclusion"> &
    Partial<Pick<Observation, "frame" | "detection">>;
  people: Directory;
  close: () => void;
  anchor?: (camera: number, seconds: number) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const track = encodeURIComponent(row.track);
  const history = useData<Journey>(
    run + "/identities/" + encodeURIComponent(row.identity),
  );
  const ranks = useData<Ranking>(run + "/ranking?track=" + track);

  const [page, go] = useState(0);
  const decisions = useData<Decision[]>(
    run + "/decisions?track=" + track + "&limit=11&offset=" + page * 10,
  );
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  const journey = history.data;
  return (
    <dialog
      className="evidence"
      ref={ref}
      aria-label="Person evidence"
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
    >
      <div className="ehead">
        <button onClick={close}>
          <ArrowLeft />
          {row.detection ? "Back to cameras" : "Back to results"}
        </button>
        <LockAction
          run={run}
          identity={row.identity}
          number={people[row.track].number}
        />
      </div>
      <div className="ebody">
        <h2>Person {people[row.track].number}</h2>
        <p>
          {camera(row.camera)} {row.frame != null && <>· Frame {row.frame}</>}
          {row.detection && (
            <> · Detection score {row.detection.confidence.toFixed(3)}</>
          )}
        </p>
        {row.exclusion && <p>No appearance descriptor for this track.</p>}
        <h3>Predicted journey</h3>
        {history.failed ? (
          <button onClick={history.retry}>Journey unavailable · Retry</button>
        ) : !journey ? (
          <p>Loading sightings…</p>
        ) : (
          <Story run={run} journey={journey} initial={row} people={people}>
            {(select, target) => (
              <div className="visits">
                {journey.timeline.map((v) => {
                  const crops = journey.crops.filter((c) => c.key === v.key);
                  const preview = () =>
                    select({ track: v.key, frame: crops[0]?.frame });
                  return (
                    <section
                      key={v.key}
                      className={v.key === target.track ? "origin" : ""}
                      onMouseEnter={preview}
                      onFocus={(e) => {
                        if (e.target === e.currentTarget) preview();
                      }}
                      tabIndex={0}
                    >
                      <b>
                        <Camera />
                        {camera(v.camera)}
                        {v.key === target.track ? " · Selected" : ""}
                      </b>
                      <small>
                        {stamp(v.start)} – {stamp(v.end)}
                      </small>
                      <button onClick={preview}>Preview sighting</button>
                      {anchor && v.start != null && (
                        <button
                          className="pv-secondary"
                          onClick={() => anchor(v.camera, v.start!)}
                        >
                          Use as search anchor
                        </button>
                      )}
                      <div className="crops">
                        {crops.length ? (
                          crops.map((c) => (
                            <button
                              key={c.frame}
                              onMouseEnter={() =>
                                select({ track: v.key, frame: c.frame })
                              }
                              onFocus={() =>
                                select({ track: v.key, frame: c.frame })
                              }
                              onClick={() =>
                                select({ track: v.key, frame: c.frame })
                              }
                            >
                              <Photo run={run} crop={c} />
                            </button>
                          ))
                        ) : (
                          <small>No saved crops</small>
                        )}
                      </div>
                    </section>
                  );
                })}
              </div>
            )}
          </Story>
        )}
        <MatchReview
          key={row.track}
          run={run}
          track={row.track}
          people={people}
        />
        <details>
          <summary>All recorded decisions</summary>
          {decisions.failed ? (
            <button onClick={decisions.retry}>
              Decisions unavailable · Retry
            </button>
          ) : decisions.data ? (
            <>
              <Results
                items={decisions.data.slice(0, 10)}
                mode="combined"
                people={people}
                track={row.track}
              />
              <button disabled={!page} onClick={() => go(page - 1)}>
                <ChevronLeft />
                Previous
              </button>
              <button
                disabled={decisions.data.length <= 10}
                onClick={() => go(page + 1)}
              >
                Next
                <ChevronRight />
              </button>
            </>
          ) : (
            <p>Loading decisions…</p>
          )}
        </details>
        <details>
          <summary>Original top ten rankings</summary>
          {ranks.failed ? (
            <button onClick={ranks.retry}>Retry archived rankings</button>
          ) : (
            ranks.data && (
              <div className="ranks">
                {(["appearance", "combined"] as const).map((mode) => (
                  <section key={mode}>
                    <h4>
                      {mode === "appearance"
                        ? "Appearance only"
                        : "Topology aware"}
                    </h4>
                    <Results
                      items={ranks.data![mode]}
                      mode={mode}
                      people={people}
                      track={row.track}
                    />
                  </section>
                ))}
              </div>
            )
          )}
        </details>
        <details>
          <summary>Developer evidence</summary>
          <pre>
            {JSON.stringify(
              {
                run,
                observation: row,
                links: journey && ("links" in journey ? journey.links : []),
              },
              null,
              2,
            )}
          </pre>
        </details>
      </div>
    </dialog>
  );
}
