import { useState, useEffect } from "react";
import type { Run } from "./src";
import { defaultName, get } from "./recordings";
import { useData } from "./evidence";
import "./release.css";

type Metrics = Record<string, number>;
type Evaluation = {
  identity?: { appearance?: Metrics; combined?: Metrics };
  verification?: { descriptors?: number };
};
type Comparison = {
  original: { model_id: string; run_id: string };
  combined_delta: Metrics;
};
const fields = [
  "precision",
  "recall",
  "f1",
  "assignment_f1",
  "false_merges",
  "splits",
];
const show = (n?: number) =>
  n == null ? "—" : Number.isInteger(n) ? n : n.toFixed(4);

export function Release() {
  const [runs, set] = useState<Run[]>([]),
    [models, registry] = useState<string[]>([]),
    [error, fail] = useState(false),
    [ready, loaded] = useState(false);
  const [id, choose] = useState(
    new URLSearchParams(location.search).get("run") ?? "",
  );
  useEffect(() => {
    async function load() {
      const list: Run[] = [];
      for (;;) {
        const page = await get<Run>("runs?limit=100&offset=" + list.length);
        list.push(...page);
        if (page.length < 100) break;
      }
      const res = await fetch("/v1/models", {
        cache: "no-store",
        signal: AbortSignal.timeout(10000),
      });
      if (!res.ok) throw Error();
      registry(Object.keys(await res.json()));
      set(list.filter((r) => r.status === "completed"));
      loaded(true);
    }
    load().catch(() => fail(true));
  }, []);
  const run =
    runs.find((r) => r.id === id) ??
    runs.find((r) => r.payload.mode === "saved") ??
    runs[0];
  const report = useData<Evaluation>(run ? run.id + "/evaluation" : "");
  const comparison = useData<Comparison>(
    run?.payload.parent_id ? run.id + "/comparison" : "",
  );
  const scores = report.data?.identity;
  return (
    <main className="releaseDesk">
      <header>
        <small>SCOUT / LOCAL REHEARSAL</small>
        <h1>Review a release</h1>
        <p>
          Private demonstration. Both reviewers must sign off separately before
          promotion.
        </p>
      </header>
      <nav>
        <a href={"/?run=" + (run?.id ?? "")}>Cameras</a>
        <a href={"/search?run=" + (run?.id ?? "")}>Search</a>
        <a href="/sessions">Upload</a>
        <a href="/faculty">Original frontend & faculty cases</a>
        <a href="/offline">Offline replay</a>
      </nav>
      <section>
        <h2>Run and model</h2>
        {error ? (
          <p role="alert">
            Live data unavailable. Use offline replay or{" "}
            <button onClick={() => location.reload()}>Retry</button>
          </p>
        ) : !ready ? (
          <p>Checking the API…</p>
        ) : !run ? (
          <p>
            No completed recordings. Upload a permitted recording or open
            offline replay.
          </p>
        ) : (
          <>
            <select
              aria-label="Review run"
              value={run.id}
              onChange={(e) => choose(e.target.value)}
            >
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  {defaultName(r)} · {r.id.slice(0, 8)}
                  {r.payload.parent_id ? " · Re-encoded" : ""}
                </option>
              ))}
            </select>
            <p>Run {run.id}</p>
            <p>Graph {run.graph_id}</p>
            <p>Encoder {run.model_id}</p>
            <p>
              {models.length} available encoder(s).{" "}
              {models.length === 1
                ? "Only the frozen baseline is registered."
                : "Select a completed re-encoding for a paired comparison."}
            </p>
            <details>
              <summary>Registered versions</summary>
              {models.map((m) => (
                <p key={m}>{m}</p>
              ))}
            </details>
            {comparison.data && (
              <p>
                Original model {comparison.data.original.model_id} ·{" "}
                <a href={"/release?run=" + comparison.data.original.run_id}>
                  Review original predictions
                </a>
              </p>
            )}
            {comparison.failed && (
              <button onClick={comparison.retry}>
                Retry paired comparison
              </button>
            )}
            {report.failed ? (
              <button onClick={report.retry}>Retry performance lookup</button>
            ) : !report.data ? (
              <p>Loading performance…</p>
            ) : (
              <>
                <h2>Recorded performance</h2>
                <p>
                  {report.data.verification?.descriptors ?? "Unknown"} indexed
                  descriptors. Original predictions remain unchanged.
                </p>
                {scores?.combined ? (
                  <>
                    <p>
                      Reference metrics are fractions or counts for this run.
                      They do not estimate the confidence of a particular match.
                    </p>
                    <div className="metricScroll">
                      <table>
                        <thead>
                          <tr>
                            <th>Metric</th>
                            <th>Appearance</th>
                            <th>Combined</th>
                            {comparison.data && <th>Change from original</th>}
                          </tr>
                        </thead>
                        <tbody>
                          {fields.map((k) => (
                            <tr key={k}>
                              <th>{k.replaceAll("_", " ")}</th>
                              <td>{show(scores.appearance?.[k])}</td>
                              <td>{show(scores.combined?.[k])}</td>
                              {comparison.data && (
                                <td>
                                  {show(comparison.data.combined_delta[k])}
                                </td>
                              )}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                ) : (
                  <p>No annotated reference scores available for this run.</p>
                )}
              </>
            )}
          </>
        )}
      </section>
      <section>
        <h2>Independent walkthrough</h2>
        <ol>
          <li>
            Upload permitted clips. Play, pause, seek and check the camera
            labels.
          </li>
          <li>
            Try text and pasted image searches. Compare rankings and inspect a
            rejected match.
          </li>
          <li>
            Lock a person. Inspect visits and gaps on the map. Play the journey
            and cancel one export before downloading a metadata report.
          </li>
          <li>
            In the original frontend choose Faculty cases. Read the scores
            before revealing the annotated reference. Verify offline replay.
          </li>
          <li>
            Record the build, session, run, findings and your own sign-off in
            the rehearsal log. Leave predictions untouched.
          </li>
        </ol>
      </section>
    </main>
  );
}
