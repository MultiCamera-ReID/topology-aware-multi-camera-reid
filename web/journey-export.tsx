import { useEffect, useRef, useState } from "react";
import type { Run } from "./src";
import type { Journey } from "./evidence";
import type { Transition } from "./person-map";
import { useLock } from "./person-lock";
import {
  csv,
  makeReport,
  montage,
  pdf,
  png,
  videoType,
  title,
  times,
  evidence,
} from "./report";
import "./journey-export.css";

type Props = {
  run: Run;
  history: Journey;
  links: Transition[];
  name: (camera: number) => string;
  version: string;
  pause: () => void;
};
export function JourneyExport(props: Props) {
  const lock = useLock(props.run.id);
  const [open, set] = useState(false);
  if (lock?.identity !== props.history.identity) return null;
  return (
    <>
      <button
        className="pv-secondary"
        disabled={!props.version || !props.run.model_id || !props.run.graph_id}
        onClick={() => {
          props.pause();
          set(true);
        }}
      >
        Export journey
      </button>
      {open && (
        <ReportDialog
          {...props}
          number={lock.number}
          close={() => set(false)}
        />
      )}
    </>
  );
}
function ReportDialog({
  run,
  history,
  links,
  name,
  version,
  number,
  close,
}: Props & { number: number; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const task = useRef<AbortController | null>(null);
  const [alias, rename] = useState("Person " + number),
    [format, choose] = useState("pdf"),
    [media, allow] = useState(false);
  const [busy, wait] = useState(false),
    [message, notify] = useState("");
  const [loaded, mark] = useState<Set<number>>(new Set());
  const video = run.payload.mode === "video";
  const report = makeReport(run, history, links, name, alias.trim(), version);
  const crops = history.timeline.map((v) =>
    history.crops.find((c) => c.key === v.key),
  );
  const count = crops.filter(Boolean).length;
  const include = video && media && ["pdf", "png", "mp4"].includes(format);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    const timeout = setTimeout(close, 5 * 60 * 1000);
    return () => {
      clearTimeout(timeout);
      task.current?.abort();
      dialog.close();
    };
  }, []);
  function reset() {
    allow(false);
    mark(new Set());
    notify("");
  }
  async function download() {
    const controller = new AbortController();
    task.current = controller;
    wait(true);
    notify("");
    try {
      const photos = include
        ? crops.map((c, i) =>
            c
              ? ref.current!.querySelector<HTMLImageElement>(
                  '[data-photo="' + i + '"]',
                )
              : null,
          )
        : [];
      if (include && photos.filter((p) => p?.naturalWidth).length !== count)
        throw Error("Wait for all previews or export without images.");
      const blob =
        format === "pdf"
          ? await pdf(report, photos, controller.signal)
          : format === "png"
            ? await png(report, photos)
            : format === "mp4"
              ? await montage(report, photos, controller.signal)
              : new Blob(
                  [
                    format === "csv"
                      ? csv(report)
                      : JSON.stringify(report, null, 2),
                  ],
                  {
                    type:
                      format === "csv"
                        ? "text/csv;charset=utf-8"
                        : "application/json",
                  },
                );
      controller.signal.throwIfAborted();
      const url = URL.createObjectURL(blob),
        link = document.createElement("a");
      link.href = url;
      link.download =
        "journey-" + run.id.slice(0, 8) + "-person-" + number + "." + format;
      setTimeout(() => URL.revokeObjectURL(url), 10000);
      link.click();
      notify("Download requested. Keep the local copy private.");
    } catch (err) {
      if (!controller.signal.aborted)
        notify(err instanceof Error ? err.message : "Export failed. Retry.");
    } finally {
      if (!controller.signal.aborted) wait(false);
    }
  }
  return (
    <dialog
      className="exportJourney"
      ref={ref}
      aria-label="Export journey"
      onCancel={close}
    >
      <h2>Export journey</h2>
      <p>{report.metadata.access}</p>
      <fieldset disabled={busy}>
        <div className="exportFields">
          <label>
            Person alias
            <input
              value={alias}
              maxLength={60}
              onChange={(e) => rename(e.target.value)}
            />
          </label>
          <label>
            Format
            <select
              value={format}
              onChange={(e) => {
                choose(e.target.value);
                reset();
              }}
            >
              <option value="pdf">Printable PDF</option>
              <option value="png">PNG path map</option>
              <option value="csv">Sighting CSV</option>
              <option value="json">Sighting JSON</option>
              {video && !!count && videoType() && (
                <option value="mp4">MP4 still montage</option>
              )}
            </select>
          </label>
        </div>
        {video && !!count && ["pdf", "png", "mp4"].includes(format) && (
          <label>
            <input
              type="checkbox"
              checked={media}
              onChange={(e) => {
                reset();
                allow(e.target.checked);
              }}
            />{" "}
            I have permission to include these recorded images.
          </label>
        )}
        {!video && <p>SCOUT reports exclude all source media.</p>}
        {format === "mp4" && (
          <p>
            Silent montage of one still per visit, up to 60 visits. Keep this
            tab visible while recording.
          </p>
        )}
        <strong>
          {include ? count + " recorded images" : "Metadata only"} ·{" "}
          {history.timeline.length} visits
        </strong>
        <small>
          {report.metadata.time_basis}. {report.metadata.notice}
        </small>
        <div className="reportPreview">
          {report.visits.map((v, i) => {
            const c = crops[i];
            return (
              <article key={v.track}>
                {include && c && (
                  <img
                    data-photo={i}
                    alt={"Visit " + v.visit + " crop"}
                    src={
                      "/v1/runs/" +
                      run.id +
                      "/crops/" +
                      encodeURIComponent(c.key) +
                      "/" +
                      c.frame
                    }
                    onLoad={() => mark((previous) => new Set([...previous, i]))}
                    onError={() =>
                      notify(
                        "Crop unavailable. Turn off images to export metadata.",
                      )
                    }
                  />
                )}
                <b>{title(v)}</b>
                <p>{times(v)}</p>
                {evidence(v).map((line) => (
                  <small key={line}>{line}</small>
                ))}
              </article>
            );
          })}
        </div>
      </fieldset>
      <p>
        Created in this tab. Preview closes after five minutes. Temporary
        download links expire after ten seconds. Saved copies remain on your
        device.
      </p>
      <p role="status">
        {busy ? "Preparing " + format.toUpperCase() + "…" : message}
      </p>
      <div className="exportFields">
        <button
          className="pv-secondary"
          onClick={() => {
            task.current?.abort();
            close();
          }}
        >
          Cancel
        </button>
        <button
          className="journeyPlay"
          disabled={
            busy ||
            !alias.trim() ||
            (include && loaded.size !== count) ||
            (format === "mp4" && !include)
          }
          onClick={download}
        >
          Download {format.toUpperCase()}
        </button>
      </div>
    </dialog>
  );
}
