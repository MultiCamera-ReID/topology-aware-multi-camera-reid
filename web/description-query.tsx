import { useEffect, useRef, useState } from "react";
import type { Scores } from "./image-query";
import type { Run } from "./src";

type Progress = { done: number; total: number; error: string | null };
export type Anchor = { camera: number; seconds: string };
export type SemanticResult = {
  description: string;
  combined: boolean;
  threshold: number;
  anchor?: Anchor;
  matches: Record<
    string,
    {
      score: number;
      text: number;
      frame: number;
      route: boolean;
      accepted: boolean;
    }
  >;
  scores: Scores;
};

export function DescriptionQuery({
  run,
  image,
  anchor,
  setAnchor,
  update,
  active,
}: {
  run: Run;
  image?: Scores;
  anchor?: Anchor;
  setAnchor: (a?: Anchor) => void;
  update: (data?: SemanticResult) => void;
  active: boolean;
}) {
  const url = "/v1/runs/" + run.id + "/semantic";
  const [progress, setProgress] = useState<Progress | null>();
  const [retry, refresh] = useState(0);
  const [description, edit] = useState("");
  const [error, report] = useState("");
  const [busy, setBusy] = useState(false);
  const [combine, setCombine] = useState(true);
  const request = useRef<AbortController | null>(null);
  useEffect(() => {
    setBusy(false);
    report("");
    return () => request.current?.abort();
  }, [image]);
  useEffect(() => {
    const controller = new AbortController();
    let timer: number;
    async function poll() {
      try {
        const response = await fetch(url, {
          signal: controller.signal,
          cache: "no-store",
        });
        if (!response.ok) throw Error();
        const state: Progress | null = await response.json();
        if (controller.signal.aborted) return;
        setProgress(state);
        if (state && !state.error && state.done < state.total)
          timer = window.setTimeout(poll, 4000);
      } catch {
        if (!controller.signal.aborted)
          setProgress({
            done: 0,
            total: 0,
            error: "Text service unavailable.",
          });
      }
    }
    void poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [url, retry]);

  async function start() {
    setBusy(true);
    report("");
    try {
      const res = await fetch(url + "/start", { method: "POST" });
      if (!res.ok) throw Error();
      refresh((n) => n + 1);
    } catch {
      report("Cannot start indexing. Check the camera service.");
    } finally {
      setBusy(false);
    }
  }
  const ready =
    progress &&
    !progress.error &&
    progress.total > 0 &&
    progress.total === progress.done;
  const combined = Boolean(image && combine);
  async function search() {
    if (!description.trim() || !ready || busy) return;
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    report("");
    try {
      const response = await fetch(url + "/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          description: description.trim(),
          anchor: anchor && { ...anchor, seconds: Number(anchor.seconds) },
          ...(combined ? { image, image_run: run.id } : {}),
        }),
      });
      const data = await response.json();
      if (controller.signal.aborted) return;
      if (!response.ok)
        throw Error(
          typeof data.detail === "string"
            ? data.detail
            : "Check your description and anchor.",
        );
      const matches: SemanticResult["matches"] = data.matches;
      const scores = Object.fromEntries(
        Object.entries(matches).map(([k, v]) => [k, v.score]),
      );
      update({
        description: description.trim(),
        combined,
        anchor,
        matches,
        scores,
        threshold: data.threshold,
      });
    } catch (e) {
      if (!controller.signal.aborted)
        report(e instanceof Error ? e.message : "Text search unavailable.");
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return (
    <form
      className="pv-panel"
      onSubmit={(e) => {
        e.preventDefault();
        void search();
      }}
    >
      <h2>Search by description</h2>
      {progress === undefined ? (
        <small>Checking text index...</small>
      ) : !progress || progress.error ? (
        <>
          <small>
            {progress?.error || "Prepare this recording for text search."}
          </small>
          <button
            type="button"
            className="pv-secondary"
            disabled={busy}
            onClick={start}
          >
            {progress ? "Retry indexing" : "Build text index"}
          </button>
        </>
      ) : !progress.total ? (
        <small>No saved crops available.</small>
      ) : !ready ? (
        <div>
          <small>
            Indexing images {progress.done} / {progress.total}. Keep the camera
            worker running.
          </small>
          <progress
            style={{ width: "100%" }}
            max={progress.total}
            value={progress.done}
          />
        </div>
      ) : (
        <small>Text search ready · {progress.total} images</small>
      )}
      <label>
        Appearance
        <textarea
          id="person-description"
          rows={3}
          required
          maxLength={300}
          value={description}
          disabled={busy}
          onChange={(e) => edit(e.target.value)}
          placeholder="Person wearing a red jacket"
        />
      </label>
      {image ? (
        <label className="pv-check">
          <input
            type="checkbox"
            disabled={busy}
            checked={combine}
            onChange={(e) => setCombine(e.target.checked)}
          />
          Combine with last image search
        </label>
      ) : (
        <small>For a combined search, search an image below first.</small>
      )}
      <label className="pv-check">
        <input
          type="checkbox"
          checked={!!anchor}
          disabled={busy}
          onChange={(e) =>
            setAnchor(
              e.target.checked
                ? { camera: run.payload.sources[0].camera, seconds: "" }
                : undefined,
            )
          }
        />
        Use a known sighting
      </label>
      {anchor && (
        <>
          <label>
            Anchor camera
            <select
              value={anchor.camera}
              disabled={busy}
              onChange={(e) =>
                setAnchor({ ...anchor, camera: +e.target.value })
              }
            >
              {run.payload.sources.map((s) => (
                <option key={s.camera} value={s.camera}>
                  Camera {s.camera}
                </option>
              ))}
            </select>
          </label>
          <label>
            Anchor time (seconds)
            <input
              type="number"
              step="any"
              required
              disabled={busy}
              value={anchor.seconds}
              onChange={(e) =>
                setAnchor({ ...anchor, seconds: e.target.value })
              }
            />
          </label>
          <small>
            Nearby scores favor plausible routes when calibrated timing is
            available.
          </small>
        </>
      )}
      {error && <p role="alert">{error}</p>}
      <button
        className="solid"
        disabled={!ready || busy || !description.trim()}
      >
        {busy
          ? "Working..."
          : combined
            ? "Search image and text"
            : "Search description"}
      </button>
      {(active || description || anchor) && (
        <button
          type="button"
          className="pv-secondary"
          onClick={() => {
            request.current?.abort();
            setBusy(false);
            report("");
            edit("");
            setAnchor();
            update();
          }}
        >
          Clear description
        </button>
      )}
    </form>
  );
}
