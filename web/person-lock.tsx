import { useEffect, useRef, useSyncExternalStore } from "react";
import { Lock, Unlock } from "lucide-react";
import { readStorage, removeStorage, writeStorage } from "./browser-storage";
import { useData, type Journey, type Visit } from "./evidence";
import "./story.css";

type Locked = { run: string; identity: string; number: number };
const key = "scout.personLock";
function subscribe(fn: () => void) {
  window.addEventListener("person-lock", fn);
  window.addEventListener("pageshow", fn);
  return () => {
    window.removeEventListener("person-lock", fn);
    window.removeEventListener("pageshow", fn);
  };
}
export function setLock(person?: Locked) {
  if (person) writeStorage("session", key, JSON.stringify(person));
  else removeStorage("session", key);
  window.dispatchEvent(new Event("person-lock"));
}
export function useLock(run?: string) {
  const saved = useSyncExternalStore(subscribe, () =>
    readStorage("session", key),
  );
  if (!saved || !run) return;
  try {
    const person: Locked = JSON.parse(saved);
    if (
      person.run === run &&
      person.identity &&
      Number.isInteger(person.number)
    )
      return person;
  } catch {
    return;
  }
}
export function useRecording(run?: string) {
  const person = useLock(run);
  useEffect(() => {
    if (run && !person && readStorage("session", key)) setLock();
  }, [run, person?.identity]);
}
export function LockAction({
  run,
  identity,
  number,
}: {
  run: string;
  identity: string;
  number: number;
}) {
  const locked = useLock(run);
  const same = locked?.identity === identity;
  return (
    <button
      className="lockAction"
      aria-pressed={same}
      onClick={() => setLock(same ? undefined : { run, identity, number })}
    >
      {same ? <Unlock /> : <Lock />}
      {same
        ? "Unlock"
        : locked
          ? "Lock instead of Person " + locked.number
          : "Lock person"}
    </button>
  );
}

export function cameraUrl(
  run: string,
  camera: number,
  frame?: number,
  seconds?: number | null,
) {
  const params = new URLSearchParams({
    run,
    camera: String(camera),
    layout: "1",
  });
  if (frame != null) params.set("frame", String(frame));
  if (seconds != null) params.set("at", String(Math.round(seconds * 1e6)));
  return "/?" + params;
}
export function VisitStrip({
  visits,
  run,
  now,
  onSelect,
  active,
}: {
  visits: Visit[];
  run: string;
  now?: number;
  onSelect?: (v: Visit) => void;
  active?: string;
}) {
  const timed = visits.filter((v) => v.start != null && v.end != null);
  const first = Math.min(...timed.map((v) => v.start!)),
    last = Math.max(...timed.map((v) => v.end!));
  const width = Math.max(0.001, last - first);
  const lanes = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const box = lanes.current;
    const item = box?.querySelector("[aria-current=true]");
    if (!active || !box || !item) return;
    const bounds = box.getBoundingClientRect(),
      row = item.getBoundingClientRect();
    if (row.bottom > bounds.bottom) box.scrollTop += row.bottom - bounds.bottom;
    if (row.top < bounds.top) box.scrollTop += row.top - bounds.top;
  }, [active]);
  return (
    <div className="visitStrip" ref={lanes} aria-label="Person timeline">
      {visits.map((v, i) => {
        const current =
          active !== undefined
            ? active === v.key
            : now != null &&
              v.start != null &&
              v.end != null &&
              now >= v.start &&
              now <= v.end;
        const content = (
          <>
            <span>
              {i + 1} · Cam {v.camera}
            </span>
            <span className="visitLane">
              {v.start != null && v.end != null ? (
                <i
                  style={{
                    left: ((v.start - first) / width) * 100 + "%",
                    width: ((v.end - v.start) / width) * 100 + "%",
                  }}
                />
              ) : (
                "Unknown"
              )}
            </span>
            <span>
              {v.start?.toFixed(2) ?? "?"} s{" "}
              {current ? (active ? "· Selected" : "· In view") : ""}
            </span>
          </>
        );
        return onSelect ? (
          <button
            key={v.key}
            aria-current={current}
            onFocus={() => {
              if (now === undefined && active === undefined) onSelect(v);
            }}
            onMouseEnter={() => {
              if (now === undefined && active === undefined) onSelect(v);
            }}
            onClick={() => onSelect(v)}
          >
            {content}
          </button>
        ) : (
          <a
            key={v.key}
            aria-current={current}
            href={cameraUrl(run, v.camera, undefined, v.start)}
          >
            {content}
          </a>
        );
      })}
    </div>
  );
}
export function LockedBar({
  run,
  now,
  select,
  onMap,
}: {
  run: string;
  now?: number;
  onMap?: boolean;
  select?: (v: Visit) => void;
}) {
  const locked = useLock(run);
  const history = useData<Journey>(
    locked && select
      ? run + "/identities/" + encodeURIComponent(locked.identity)
      : "",
  );
  if (!locked) return null;
  return (
    <section className="lockBar">
      <div>
        <strong>
          <Lock /> Locked · Person {locked.number}
        </strong>
        {!onMap && <a href={"/map?run=" + run}>Person map</a>}
        <button onClick={() => setLock()}>Unlock</button>
      </div>
      {history.data && select && (
        <VisitStrip
          run={run}
          visits={history.data.timeline}
          now={now}
          onSelect={select}
        />
      )}
      {history.failed && (
        <button onClick={history.retry}>Timeline unavailable · Retry</button>
      )}
    </section>
  );
}
