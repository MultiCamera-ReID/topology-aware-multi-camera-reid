import { useWorkspaceActive } from "./workspace-active";
import { useEffect, useState, type FormEvent } from "react";
import { operationsApi } from "./indexing-panel";
import {
  SuggestionQueue,
  connectionKey,
  suggestionProtected,
  type Camera,
  type MapReviewPolicy,
  type ReviewSuggestion,
  type Run,
} from "./map-generation";

type Settings = {
  camera_ids: string[];
  clocks_verified: boolean;
  enabled: boolean;
  lookback_hours: number;
};
type Updates = Settings & MapReviewPolicy & {
  published_keys: string[];
  published_revision: number;
  run?: Run | null;
  status?: string | null;
  last_checked_at?: string | null;
};

export function MapUpdates({
  site,
  zone,
  cameras,
  policy,
  drafted,
  onReview,
}: {
  site: string;
  zone: string;
  cameras: Camera[];
  policy: MapReviewPolicy;
  drafted: string[];
  onReview: ReviewSuggestion;
}) {
  const url = `/v2/sites/${site}/topology/updates`;
  const [open, setOpen] = useState(false);
  const [settings, setSettings] = useState<Settings>();
  const [saved, setSaved] = useState<Updates>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [refreshError, setRefreshError] = useState("");
  const [message, setMessage] = useState("");
  const name = (id: string) =>
    cameras.find((camera) => camera.id === id)?.name ?? id;
  const label = (key: string) => {
    const [kind, source, target] = key.split(":");
    return `${name(source)} ${kind === "overlap" ? "↔" : "→"} ${name(target)}`;
  };
  const stamp = (value: string) =>
    new Date(value).toLocaleString(undefined, { timeZone: zone });

  const workspaceActive = useWorkspaceActive();
  useEffect(() => {
    if (!workspaceActive || !open || busy) return;
    let current = true;
    let timer: ReturnType<typeof setTimeout>;
    const refresh = async () => {
      try {
        const latest = await operationsApi<Updates>(url);
        if (current) {
          setSaved(latest);
          setSettings((previous) => previous ?? latest);
          setRefreshError("");
        }
      } catch (failure) {
        if (current) setRefreshError((failure as Error).message);
      }
      if (current) timer = setTimeout(refresh, 2500);
    };
    void refresh();
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [open, busy, url, workspaceActive]);

  async function save(body: Settings, confirmation: string) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const updated = await operationsApi<Updates>(url, "PUT", body);
      setSaved(updated);
      setSettings(updated);
      setMessage(confirmation);
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!settings) return;
    const { enabled, camera_ids, clocks_verified, lookback_hours } = settings;
    void save(
      { enabled, camera_ids, clocks_verified, lookback_hours },
      enabled ? "Automatic suggestions enabled." : "Automatic suggestions paused.",
    );
  }

  function pause() {
    if (!saved) return;
    const { camera_ids, clocks_verified, lookback_hours } = saved;
    void save({ enabled: false, camera_ids, clocks_verified, lookback_hours }, "Automatic suggestions paused.");
  }

  const run = saved?.run;
  const reportId = run?.id;
  const reports = run?.result;
  const pending = new Set(reports?.suggestions
    .filter((edge) => !suggestionProtected(edge, policy))
    .map(connectionKey).filter((key) => !policy.rejected.includes(key) &&
      !saved?.published_keys.includes(key) && !drafted.includes(key)));
  return (
    <details
      className="site-map-history map-generation"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>Keep suggesting</summary>
      {open && (
        <div className="archive-ops">
          <p>
            Check again as selected cameras finish indexing. Suggestions wait for review before they reach your draft.
          </p>
          {settings && (
            <form className="ops-card" onSubmit={submit}>
              <label>
                <input
                  type="checkbox"
                  checked={settings.enabled}
                  disabled={busy}
                  onChange={(event) =>
                    setSettings({
                      ...settings,
                      enabled: event.target.checked,
                      camera_ids:
                        event.target.checked && settings.camera_ids.length === 0
                          ? cameras.slice(0, 24).map(({ id }) => id)
                          : settings.camera_ids,
                    })
                  }
                />{" "}
                Keep suggesting as footage becomes searchable
              </label>
              <fieldset disabled={busy || !settings.enabled}>
                <legend>Update scope</legend>
                <label>
                  Hours before the newest searchable footage{" "}
                  <input
                    type="number"
                    min={1}
                    max={12}
                    required
                    value={settings.lookback_hours || ""}
                    onChange={(event) =>
                      setSettings({
                        ...settings,
                        lookback_hours: Number(event.target.value),
                      })
                    }
                  />
                </label>
                <small>
                  Choose 2 to 24 cameras. Every update uses compatible indexed
                  tracks from this window.
                </small>
                <div className="map-generation-cameras">
                  {cameras.map((camera) => (
                    <label key={camera.id}>
                      <input
                        type="checkbox"
                        checked={settings.camera_ids.includes(camera.id)}
                        disabled={
                          settings.camera_ids.length === 24 &&
                          !settings.camera_ids.includes(camera.id)
                        }
                        onChange={(event) =>
                          setSettings({
                            ...settings,
                            camera_ids: event.target.checked
                              ? [...settings.camera_ids, camera.id]
                              : settings.camera_ids.filter(
                                  (id) => id !== camera.id,
                                ),
                          })
                        }
                      />{" "}
                      {camera.name}
                    </label>
                  ))}
                </div>
                <label>
                  <input
                    type="checkbox"
                    required
                    checked={settings.clocks_verified}
                    onChange={(event) =>
                      setSettings({
                        ...settings,
                        clocks_verified: event.target.checked,
                      })
                    }
                  />{" "}
                  I verified that these cameras use synchronized clocks.
                </label>
              </fieldset>
              <button
                className="ops-primary"
                type="submit"
                disabled={
                  busy ||
                  (settings.enabled &&
                    (settings.camera_ids.length < 2 ||
                      !settings.clocks_verified))
                }
              >
                Save automatic check settings
              </button>
            </form>
          )}
          {error && <p role="alert">{error}</p>}
          {refreshError && (
            <p role="alert">Update status unavailable. {refreshError}</p>
          )}
          {message && <p role="status">{message}</p>}
          {saved && (
            <section className="ops-card">
              <h3>Automatic suggestions {saved.enabled ? "on" : "off"}</h3>
              {saved.last_checked_at && <p>Last checked {stamp(saved.last_checked_at)}</p>}
              {saved.enabled && <button disabled={busy} onClick={pause}>Pause automatic suggestions</button>}
              {saved.status && <p role="status">{saved.status}</p>}
              {saved.enabled && !run && !saved.status && (
                <p>Waiting for the next index check.</p>
              )}
              {run && (
                <p role="status">
                  <span className="ops-pill">{run.state}</span> {run.pairs_done}{" "}
                  of {run.pairs_total} camera pairs checked
                </p>
              )}
              {run?.error && <p role="alert">{run.error}</p>}
              {reports && reportId && (
                <div className="archive-ops">
                  <p>
                    {stamp(run.review.starts_at)} to {stamp(run.review.ends_at)}{" "}
                    ({zone})
                  </p>
                  <p>
                    {reports.metrics.reused_pairs ?? 0} camera pairs reused
                    previous evidence. {reports.metrics.recomputed_pairs ?? 0}{" "}
                    pairs recalculated.
                  </p>
                  <p>
                    {pending.size} pending {pending.size === 1 ? "connection" : "connections"}.
                    {saved.published_revision > 0 && ` Latest published revision ${saved.published_revision}.`}
                  </p>
                  {run.review.reason && <p>{run.review.reason}</p>}
                  {reports.changes?.withdrawn.map((edge) => (
                    <p key={connectionKey(edge)}>
                      Evidence no longer supports {label(connectionKey(edge))}.
                      {saved.published_keys.includes(connectionKey(edge)) &&
                        " This connection is still on the published map."}
                    </p>
                  ))}
                  <SuggestionQueue suggestions={reports.suggestions} runId={reportId}
                    name={name} policy={policy} published={saved.published_keys} drafted={drafted} onReview={onReview} />
                </div>
              )}
            </section>
          )}
        </div>
      )}
    </details>
  );
}
