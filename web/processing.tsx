import { useEffect, useState } from "react";
import type { Run } from "./src";

type Info = {
  name: string;
  media: boolean;
  indexed: boolean;
  graph: boolean;
  worker: boolean;
  expired: boolean;
};
const stages = [
  "Detecting people, tracking and encoding appearances",
  "Linking tracks across cameras",
  "Finalizing results",
  "Building search index",
];

export function Processing({
  run,
  refresh,
  review,
}: {
  run: Run;
  refresh: () => void;
  review: string;
}) {
  const [info, set] = useState<Info>();
  const [error, fail] = useState("");
  const [saving, save] = useState(false);
  const path = "/v1/sessions/jobs/" + run.id;
  useEffect(() => {
    const controller = new AbortController();
    fetch(path, { signal: controller.signal, cache: "no-store" })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((data) => {
        set(data);
        fail("");
      })
      .catch(() => {
        if (!controller.signal.aborted)
          fail("Job details unavailable. Refresh to reconnect.");
      });
    return () => controller.abort();
  }, [run, path]);
  async function control(action: string) {
    if (
      action === "cancel" &&
      !confirm("Cancel processing? Completed stages will be kept.")
    )
      return;
    save(true);
    try {
      const r = await fetch(path + "/" + action, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ attempt: run.attempt }),
      });
      if (!r.ok) throw Error();
      refresh();
    } catch {
      fail("Could not update this job. Refresh and check its status.");
    } finally {
      save(false);
    }
  }
  const done = run.status === "completed";
  const failed = run.status === "failed";
  const queued = run.status === "pending";
  const count = Object.keys(run.checkpoint).length;
  const cancelled = run.error?.startsWith("Cancelled");
  const title = done
    ? "Processing complete"
    : failed
      ? cancelled
        ? "Cancelled"
        : "Processing failed"
      : queued
        ? "Queued"
        : info?.expired
          ? "Waiting for worker recovery"
          : stages[count];
  return (
    <section className="processing" aria-live="polite">
      <h2>
        {info?.name || "Recording"} · {title}
      </h2>
      <progress
        aria-label="Processing progress"
        value={done ? 4 : count}
        max={4}
      />
      <p>
        {count} of 3 stages saved · Attempt {run.attempt}
      </p>
      {info && (
        <p>
          Camera media {info.media ? "ready" : "missing"} · Search{" "}
          {info.indexed
            ? "ready"
            : done
              ? "unavailable — no indexed tracks"
              : "pending"}{" "}
          · Graph {info.graph ? "ready (uncalibrated)" : "pending"}
        </p>
      )}
      {queued && info && !info.worker && (
        <p>
          Waiting for the native worker. If this persists, restart the local
          processing launcher.
        </p>
      )}
      {failed && (
        <p>
          {run.error}{" "}
          {!cancelled &&
            "Check the source videos, model files and worker log before retrying."}
        </p>
      )}
      {error && (
        <p role="alert">
          {error} <button onClick={refresh}>Refresh</button>
        </p>
      )}
      {done ? (
        info?.indexed ? (
          <a className="solid" href={review + "&view=search"}>
            Search people
          </a>
        ) : (
          <a href="/sessions">Upload another recording</a>
        )
      ) : (
        <button
          className="solid"
          disabled={saving}
          onClick={() => control(failed ? "retry" : "cancel")}
        >
          {failed ? "Retry processing" : "Cancel processing"}
        </button>
      )}
    </section>
  );
}
