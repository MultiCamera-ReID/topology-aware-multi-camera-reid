import { useWorkspaceActive } from "./workspace-active";
import { useEffect, useRef, useState } from "react";
import { useData, type Observation, type Visit } from "./evidence";
import { cameraUrl } from "./person-lock";
import { Highlight, type Camera } from "./story";

type Props = {
  run: string;
  identity: string;
  visit: Visit;
  camera?: Camera;
  playing: boolean;
  finish: () => void;
};
type Sample = { frame: number; times: Record<string, number | null> };

// One keyed player per visit. Never carry a clock or detection across cameras.
export function JourneyClip({
  run,
  identity,
  visit,
  camera,
  playing,
  finish,
}: Props) {
  const windowData = useData<{ items: Observation[] }>(
    run +
      "/identities/" +
      encodeURIComponent(identity) +
      "/window?track=" +
      encodeURIComponent(visit.key),
  );
  const timeline = camera?.timeline;
  const videoMode = !!timeline?.length;
  const samples = useData<Sample[]>(
    !videoMode && camera ? run + "/previews" : "",
  );
  const rows =
    windowData.data?.items.filter(
      (o) => o.track === visit.key && o.camera === visit.camera,
    ) ?? [];
  const available = new Set(
    samples.data
      ?.filter((s) => s.times[visit.camera] != null)
      .map((s) => s.frame),
  );
  const frames = videoMode ? rows : rows.filter((o) => available.has(o.frame));
  const first = frames[0];
  const point = timeline?.find((p) => p[0] === first?.frame);
  const origin = timeline?.[0]?.[1] ?? 0;
  const start = point ? (point[1] - origin) / 1e6 : 0;
  const period = (camera?.period ?? 100000) / 1e6;
  const end = Math.min(
    start + 3,
    visit.end == null ? start + 3 : visit.end - origin / 1e6 + period,
  );
  const video = useRef<HTMLVideoElement>(null);
  const [clock, tick] = useState<number>(),
    [index, move] = useState(0),
    [error, fail] = useState(false);
  const [loaded, ready] = useState(false);
  const waiting =
    !windowData.failed &&
    !error &&
    (!windowData.data ||
      (!videoMode && camera && !samples.data && !samples.failed));
  const missing =
    error ||
    windowData.failed ||
    (!waiting && (!first || (videoMode && (!point || end <= start))));
  const frame = frames[index];
  const time = origin + (clock ?? start) * 1e6;
  const detection = videoMode
    ? [...rows]
        .reverse()
        .find(
          (o) =>
            o.timestamp_us != null &&
            o.timestamp_us <= time + 1 &&
            time - o.timestamp_us < period * 1e6,
        )
    : frame;
  const src = "/v1/runs/" + run;
  const workspaceActive = useWorkspaceActive();
  useEffect(() => {
    if (!workspaceActive || !playing) return;
    if (missing) {
      const id = setTimeout(finish, 1400);
      return () => clearTimeout(id);
    }
    if (!loaded || waiting) {
      const id = setTimeout(() => fail(true), 12000);
      return () => clearTimeout(id);
    }
    if (videoMode) {
      const el = video.current;
      if (!el) return;
      let stopped = false;
      let callback = 0;
      function update(_: number, meta: VideoFrameCallbackMetadata) {
        if (stopped || !el) return;
        tick(meta.mediaTime);
        if (meta.mediaTime >= end) {
          el.pause();
          finish();
          return;
        }
        callback = el.requestVideoFrameCallback(update);
      }
      if (el.requestVideoFrameCallback)
        callback = el.requestVideoFrameCallback(update);
      el.play().catch(() => {
        if (!stopped) fail(true);
      });
      return () => {
        stopped = true;
        el.pause();
        if (callback) el.cancelVideoFrameCallback(callback);
      };
    }
    const next = frames[index + 1];
    const elapsed =
      ((next?.timestamp_us ?? 0) - (first?.timestamp_us ?? 0)) / 1e6;
    const gap = ((next?.timestamp_us ?? 0) - (frame?.timestamp_us ?? 0)) / 1e6;
    const more = !!next && elapsed <= 3 && gap >= 0 && gap <= 1;
    const id = setTimeout(
      () => {
        if (more) {
          ready(false);
          move(index + 1);
        } else finish();
      },
      more ? Math.max(120, gap * 1000) : 800,
    );
    return () => clearTimeout(id);
  }, [
    workspaceActive,
    playing,
    missing,
    loaded,
    waiting,
    videoMode,
    index,
    end,
    finish,
    first?.timestamp_us,
    frame?.timestamp_us,
    frames.length,
  ]);
  if (missing)
    return (
      <p role="status">
        Footage unavailable for this visit. {playing ? "Skipping clip…" : ""}
      </p>
    );
  if (waiting) return <p>Finding recorded frames…</p>;
  const seek = cameraUrl(
    run,
    visit.camera,
    videoMode ? first.frame : frame.frame,
    visit.start,
  );
  return (
    <div className="journeyClip">
      <a
        className="storyMedia"
        href={seek}
        aria-label="Open this visit in camera"
      >
        {videoMode ? (
          <video data-workspace-clock
            ref={video}
            muted
            playsInline
            preload="auto"
            src={src + "/playback/" + visit.camera + "/video"}
            onLoadedMetadata={(e) => {
              e.currentTarget.currentTime = start;
              tick(start);
              ready(true);
            }}
            onTimeUpdate={(e) => {
              const el = e.currentTarget;
              if (!el.requestVideoFrameCallback) tick(el.currentTime);
              if (playing && el.currentTime >= end) {
                el.pause();
                finish();
              }
            }}
            onEnded={() => {
              if (playing) finish();
            }}
            onError={() => fail(true)}
          />
        ) : (
          <img
            key={frame.frame}
            src={src + "/previews/" + frame.frame + "/" + visit.camera}
            alt={"Sampled frame " + frame.frame}
            onLoad={() => ready(true)}
            onError={() => fail(true)}
          />
        )}
        {detection && <Highlight observation={detection} />}
      </a>
      <div className="storyActions">
        <a href={seek}>Open camera</a>
        <small>
          {videoMode ? "Video" : "Sampled footage"} ·{" "}
          {detection ? "Frame " + detection.frame : "Between detections"}
        </small>
      </div>
    </div>
  );
}
