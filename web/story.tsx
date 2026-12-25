import { useEffect, useRef, useState } from "react";
import {
  useData,
  type Observation,
  type Directory,
  type Journey,
  type Visit,
} from "./evidence";
import { cameraUrl, VisitStrip } from "./person-lock";

export type Camera = {
  camera: number;
  name: string;
  timeline?: [number, number][];
  period?: number;
};
type Sample = { frame: number; times: Record<string, number | null> };
type Target = { track: string; frame?: number };
type Window = { items: Observation[]; frame: number };
const stamp = (s: number | null) =>
  s == null ? "Time unavailable" : s.toFixed(3) + " s";
const moment = (o: Observation) =>
  o.timestamp_us == null ? null : o.timestamp_us / 1e6;

function FramePreview({
  run,
  identity,
  target,
  media,
}: {
  run: string;
  identity: string;
  target: Target;
  media: Camera[];
}) {
  const query = new URLSearchParams({ track: target.track });
  if (target.frame != null) query.set("frame", String(target.frame));
  const observations = useData<Window>(
    run + "/identities/" + encodeURIComponent(identity) + "/window?" + query,
  );
  const rows = observations.data?.items ?? [];
  const selected = rows.find((o) => o.frame === observations.data?.frame);
  const camera = media.find((c) => c.camera === selected?.camera);
  const samples = useData<Sample[]>(
    camera && !camera.timeline?.length ? run + "/previews" : "",
  );
  const [missing, fail] = useState(false);
  const [playing, play] = useState(false);
  const [position, move] = useState(0);
  const video = useRef<HTMLVideoElement>(null);
  const available = new Set(
    samples.data
      ?.filter((p) => selected && String(selected.camera) in p.times)
      .map((p) => p.frame),
  );
  const frames = rows.filter((o) => available.has(o.frame));
  const closest = frames.reduce(
    (best, o) =>
      Math.abs(o.frame - selected!.frame) <
      Math.abs(best.frame - selected!.frame)
        ? o
        : best,
    frames[0],
  );
  const sampled = playing ? frames[position] : closest;
  const timeline = camera?.timeline;
  const continuous = !!timeline?.length;
  const point = timeline?.find((p) => p[0] === selected?.frame);
  const start = point && timeline ? (point[1] - timeline[0][1]) / 1e6 : 0;
  const [clock, tick] = useState(start);
  // Match the overlay to the decoded frame, including on high frame-rate media.
  useEffect(() => {
    const element = video.current;
    if (!playing || !element || !element.requestVideoFrameCallback) return;
    let handle: number;
    function update(_: number, info: VideoFrameCallbackMetadata) {
      if (!element || element.paused) return;
      tick(info.mediaTime);
      if (info.mediaTime >= start + 3) {
        element.pause();
        element.currentTime = start;
        play(false);
        return;
      }
      handle = element.requestVideoFrameCallback(update);
    }
    handle = element.requestVideoFrameCallback(update);
    return () => element.cancelVideoFrameCallback(handle);
  }, [playing, start]);
  useEffect(() => {
    if (!playing || continuous || frames.length < 2) return;
    const id = setTimeout(
      () => {
        const next = frames[position + 1];
        if (
          !next ||
          next.frame - closest.frame > 25 ||
          next.frame - frames[position].frame > 5
        ) {
          play(false);
          return;
        }
        move(position + 1);
      },
      Math.min(
        600,
        Math.max(
          60,
          ((frames[position + 1]?.timestamp_us ?? 0) -
            (frames[position]?.timestamp_us ?? 0)) /
            1000,
        ),
      ),
    );
    return () => clearTimeout(id);
  }, [playing, continuous, position, frames.length]);
  if (observations.failed)
    return (
      <button onClick={observations.retry}>
        Observation unavailable · Retry
      </button>
    );
  if (!selected) return <p>Loading observation...</p>;
  const time = moment(selected);
  const current =
    continuous && playing && timeline
      ? [...rows]
          .reverse()
          .find(
            (o) =>
              o.timestamp_us != null &&
              o.timestamp_us <= timeline[0][1] + clock * 1e6 &&
              timeline[0][1] + clock * 1e6 - o.timestamp_us <=
                (camera?.period ?? 100000),
          )
      : continuous
        ? selected
        : sampled;
  const source = "/v1/runs/" + run;
  const ready = continuous ? !!point : !!sampled;
  const usable = !missing && ready;
  const seek = usable
    ? cameraUrl(
        run,
        selected.camera,
        continuous ? selected.frame : sampled.frame,
        continuous ? time : moment(sampled),
      )
    : undefined;
  const stop = () => {
    play(false);
    move(0);
    tick(start);
    if (video.current) {
      video.current.pause();
      video.current.currentTime = start;
    }
  };
  return (
    <div className="storyPreview">
      <strong>
        {camera?.name ?? "Camera " + selected.camera} · Frame {selected.frame}
      </strong>
      <p>
        {stamp(time)} · Detector {selected.detection.confidence.toFixed(3)}
      </p>
      {usable ? (
        <a
          className="storyMedia"
          href={seek}
          data-seek
          aria-label="Seek to this camera frame"
        >
          {continuous ? (
            <video
              ref={video}
              muted
              playsInline
              preload="auto"
              src={source + "/playback/" + selected.camera + "/video"}
              onLoadedMetadata={(e) => {
                e.currentTarget.currentTime = start;
                tick(start);
              }}
              onTimeUpdate={(e) => {
                const t = e.currentTarget.currentTime;
                if (!e.currentTarget.requestVideoFrameCallback) tick(t);
                if (playing && t >= start + 3) stop();
              }}
              onEnded={stop}
              onError={() => fail(true)}
            />
          ) : (
            <img
              src={source + "/previews/" + sampled.frame + "/" + sampled.camera}
              alt={"Recorded sample " + sampled.frame}
              onError={() => fail(true)}
            />
          )}
          {current && <Highlight observation={current} />}
        </a>
      ) : (
        <small>
          {!media.length ||
          (!continuous && !!camera && !samples.data && !samples.failed)
            ? "Checking footage..."
            : "Frame unavailable for this detection."}
        </small>
      )}
      {!continuous && sampled && (
        <small>
          Sampled footage · Frame {sampled.frame}
          {sampled.frame !== selected.frame && !playing
            ? " (nearest available in this sighting)"
            : ""}
        </small>
      )}
      <div className="storyActions">
        {usable && (continuous || frames.length > 1) ? (
          <button
            onClick={() => {
              if (playing) {
                stop();
                return;
              }
              if (continuous && video.current) {
                video.current.currentTime = start;
                video.current.play().catch(() => {
                  play(false);
                  fail(true);
                });
              } else move(Math.max(0, frames.indexOf(closest) - 2));
              play(true);
            }}
          >
            {playing
              ? "Stop clip"
              : continuous
                ? "Play 3 s clip"
                : "Play sampled clip"}
          </button>
        ) : (
          <small>Clip unavailable</small>
        )}
        {usable && (
          <a data-seek href={seek}>
            Open camera
          </a>
        )}
      </div>
    </div>
  );
}
export function Highlight({ observation: o }: { observation: Observation }) {
  const [x, y, r, b] = o.detection.box;
  return (
    <span
      className="storyBox"
      style={{
        left: (x / o.width) * 100 + "%",
        top: (y / o.height) * 100 + "%",
        width: ((r - x) / o.width) * 100 + "%",
        height: ((b - y) / o.height) * 100 + "%",
      }}
    />
  );
}

export function Story({
  run,
  journey,
  initial,
  people,
  children,
}: {
  run: string;
  journey: Journey;
  initial: Target;
  people: Directory;
  children: (
    select: (target: Target) => void,
    active: Target,
  ) => React.ReactNode;
}) {
  const [target, choose] = useState(initial);
  const [tab, view] = useState("Sightings");
  const [page, turn] = useState(0);
  const manifest = useData<Camera[]>(run + "/playback");
  const media = manifest.data ?? [];
  const all = useData<{ items: Observation[]; more: boolean }>(
    tab === "All detections"
      ? run +
          "/identities/" +
          encodeURIComponent(journey.identity) +
          "/detections?limit=16&offset=" +
          page * 16
      : "",
  );
  const select = (next: Target) =>
    choose((old) =>
      old.track === next.track && old.frame === next.frame ? old : next,
    );
  const visit = (v: Visit) =>
    select({
      track: v.key,
      frame: journey.crops.find((c) => c.key === v.key)?.frame,
    });
  const starts = journey.timeline.flatMap((v) =>
    v.start == null ? [] : [v.start],
  );
  const ends = journey.timeline.flatMap((v) => (v.end == null ? [] : [v.end]));
  const cover =
    journey.crops.find(
      (c) => c.key === initial.track && c.frame === initial.frame,
    ) ??
    [...journey.crops].sort((a, b) => (b.quality ?? 0) - (a.quality ?? 0))[0];
  const [broken, hide] = useState(false);
  const active = journey.timeline.find((v) => v.key === target.track);
  return (
    <>
      <div className="storySummary">
        {cover && !broken ? (
          <img
            src={
              "/v1/runs/" +
              run +
              "/crops/" +
              encodeURIComponent(cover.key) +
              "/" +
              cover.frame
            }
            onError={() => hide(true)}
            alt="Representative sighting"
          />
        ) : (
          <small>No representative image</small>
        )}
        <div>
          <strong>
            {journey.timeline.length} sightings ·{" "}
            {new Set(journey.timeline.map((v) => v.camera)).size} cameras
          </strong>
          <p>First seen {stamp(starts.length ? Math.min(...starts) : null)}</p>
          <p>Last seen {stamp(ends.length ? Math.max(...ends) : null)}</p>
        </div>
      </div>
      <div className="storyTabs">
        {["Sightings", "Timeline", "All detections"].map((name) => (
          <button
            key={name}
            aria-pressed={name === tab}
            onClick={() => view(name)}
          >
            {name}
          </button>
        ))}
      </div>
      <div className="storyGrid">
        <div className="storyList">
          {tab === "Sightings" ? (
            children(select, target)
          ) : tab === "Timeline" ? (
            <VisitStrip run={run} visits={journey.timeline} onSelect={visit} />
          ) : all.failed ? (
            <button onClick={all.retry}>Detections unavailable · Retry</button>
          ) : !all.data ? (
            <p>Loading detections...</p>
          ) : (
            <>
              <div className="storyActions">
                <button disabled={!page} onClick={() => turn(page - 1)}>
                  Previous detections
                </button>
                Page {page + 1}
                <button
                  disabled={!all.data.more}
                  onClick={() => turn(page + 1)}
                >
                  Next detections
                </button>
              </div>
              {all.data.items.map((o) => {
                const preview = () =>
                  select({ track: o.track, frame: o.frame });
                return (
                  <button
                    key={o.track + ":" + o.frame}
                    className="detectionRow"
                    aria-pressed={
                      o.track === target.track && o.frame === target.frame
                    }
                    onMouseEnter={preview}
                    onFocus={preview}
                    onClick={preview}
                  >
                    <strong>
                      Camera {o.camera} · Frame {o.frame}
                    </strong>
                    <small>
                      {stamp(moment(o))} · Detector{" "}
                      {o.detection.confidence.toFixed(3)}
                    </small>
                  </button>
                );
              })}
              {!all.data.items.length && <p>No recorded detections.</p>}
            </>
          )}
        </div>
        <aside>
          {manifest.failed ? (
            <button onClick={manifest.retry}>
              Camera media unavailable · Retry
            </button>
          ) : (
            <FramePreview
              key={target.track + ":" + target.frame}
              target={target}
              media={media}
              run={run}
              identity={journey.identity}
            />
          )}
          <h4>Association evidence</h4>
          {journey.links
            ?.filter((l) => l.a === target.track || l.b === target.track)
            .map((l) => (
              <p key={l.a + l.b}>
                Appearance cosine {l.cosine?.toFixed(3) ?? "unavailable"} ·
                Association{" "}
                {l.variants.combined?.[0]?.toFixed(3) ?? "unavailable"} ·{" "}
                {l.variants.combined?.[1]?.replaceAll("_", " ")}
              </p>
            ))}
          {!journey.links?.length && (
            <small>No accepted link for this sighting.</small>
          )}
          {!!active?.alternatives?.length && (
            <details>
              <summary>
                Uncertain alternatives ({active.alternatives.length})
              </summary>
              {active.alternatives.map((a) => (
                <p key={a.other}>
                  Person {people[a.other]?.number ?? "?"} ·{" "}
                  {a.action.replaceAll("_", " ")} ·{" "}
                  {a.reason.replaceAll("_", " ")} ·{" "}
                  {a.score?.toFixed(3) ?? "unavailable"}
                </p>
              ))}
            </details>
          )}
        </aside>
      </div>
    </>
  );
}
