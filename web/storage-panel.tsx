import { useUnsavedWork, useWorkspaceActive } from "./workspace-active";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { operationsApi, storageSize } from "./indexing-panel";
import { describeStorageLimit, formatSiteDateTime, pluralCount } from "./ui-format";
import "./archive-operations.css";
import "./storage-panel.css";

type Outcome = {
  evicted_segments: number;
  removed_crop_files: number;
  crop_delete_errors: number;
  bytes_released: number;
  within_budget: boolean;
};
type Cache = {
  policy: {
    max_bytes: number;
    max_age_days: number;
    crop_retention_days: number;
    rolling_days: number | null;
  };
  usage: {
    vector_bytes: number;
    crop_bytes: number;
    total_bytes: number;
    crop_count: number;
    unmeasured_crops: number;
  };
  volume: {
    free_bytes: number | null;
    total_bytes: number | null;
    reserve_bytes: number;
    paused: boolean;
  };
  database_bytes: number;
  source_bytes: number;
  saved_metadata: { map_bytes: number; journey_bytes: number };
  capacity: { estimated_days_to_limit: number | null; remaining_bytes: number };
  pending_files: number;
  failed_files: number;
  last_cleanup: { ran_at: string; summary: Outcome } | null;
};
type CleanupPreview = {
  review_key: string;
  expires_at: number;
  vector_only_segments: number;
  expired_evidence_segments: number;
  estimated_managed_bytes_released: number;
  deletions_already_queued: number;
  examples: {
    id: string;
    camera: string;
    starts_at: string;
    ends_at: string;
    action: string;
  }[];
};
type ResetAction = "clear" | "rebuild";
type ResetReview = {
  review_key: string;
  expires_at: number;
  camera: string;
  estimated_bytes: number;
  first_recording: string | null;
  last_recording: string | null;
  recordings: number;
  unavailable: number;
  eligible_seconds: number;
  work_items: number;
  running: number;
  saved_reviews: number;
  shared_requests: number;
  already_held: boolean;
  new_work_seconds: number;
  baseline_stages: string[];
};
const MIB = 1024 ** 2;

function StorageReadiness({ data, readError, refresh, openCleanup, busy }: {
  data?: Cache;
  readError: string;
  refresh: () => void;
  openCleanup: () => void;
  busy: boolean;
}) {
  const disk = data?.volume;
  const free = disk?.free_bytes;
  const aboveReserve = free != null && disk ? Math.max(0, free - disk.reserve_bytes) : null;
  const used = data?.usage.total_bytes;
  const limit = data?.policy.max_bytes;
  const incomplete = Boolean(data?.usage.unmeasured_crops);
  const status = readError || data
    ? describeStorageLimit({
      readError,
      freeBytes: free,
      reserveBytes: disk?.reserve_bytes ?? 0,
      diskPaused: Boolean(disk?.paused),
      usedBytes: used,
      limitBytes: limit,
      unmeasuredCrops: data?.usage.unmeasured_crops ?? 0,
    })
    : {
      key: "unknown" as const,
      limitingResource: "Checking readings…",
      title: "Checking storage",
      action: "Reading the site search allowance and server disk.",
    };
  const shortfall = status.key === "disk" && disk && free != null
    ? ` Free at least ${storageSize(Math.max(0, disk.reserve_bytes - free))} to meet the server reserve.`
    : "";
  const totalMeasured = (data?.usage.vector_bytes ?? 0) + (data?.usage.crop_bytes ?? 0);
  const vectorPct = totalMeasured > 0 ? Math.round((data!.usage.vector_bytes / totalMeasured) * 100) : 0;
  const cropPct = totalMeasured > 0 ? Math.max(0, 100 - vectorPct) : 0;
  return (
    <section className="ops-card storage-overview" aria-label="Storage readiness" data-state={status.key}>
      <div className="storage-overview-head">
        <h2>{status.title}</h2>
        <span className="storage-limit-pill" data-state={status.key}>{status.limitingResource}</span>
      </div>
      <p role={readError ? "alert" : undefined}>{status.action}{shortfall}</p>
      {data && (
        <div className="storage-primary-grid">
          <div className="storage-area" aria-label="Search storage limit">
            <h3>Search storage limit</h3>
            {readError ? <p>Reading unavailable</p> : (
              <>
                <p>
                  <strong>{incomplete ? "At least " : ""}{storageSize(used)} of {storageSize(limit)} used</strong>
                  {" · "}
                  {used != null && limit != null && used > limit
                    ? "Over allowance by " + storageSize(used - limit)
                    : storageSize(data.capacity.remaining_bytes) + " remaining"}
                </p>
                <progress value={used} max={limit} aria-label="Site search-data budget" />
                <div className="storage-breakdown" aria-label="Measured search data breakdown">
                  <div className="storage-stack-bar" aria-hidden="true">
                    {vectorPct > 0 && <i className="storage-bar-features" style={{ width: `${vectorPct}%` }} />}
                    {cropPct > 0 && <i className="storage-bar-thumbs" style={{ width: `${cropPct}%` }} />}
                  </div>
                  <div className="storage-stack-legend">
                    <span><i className="storage-bar-features" aria-hidden="true" />Search features: {storageSize(data.usage.vector_bytes)}</span>
                    <span><i className="storage-bar-thumbs" aria-hidden="true" />Thumbnails: {storageSize(data.usage.crop_bytes)} ({pluralCount(data.usage.crop_count, "image")})</span>
                  </div>
                </div>
                {incomplete && (
                  <small className="storage-warning-inline">
                    {pluralCount(data.usage.unmeasured_crops, "older image")} awaiting measurement — site usage is a lower bound.
                  </small>
                )}
              </>
            )}
          </div>
          <div className="storage-area" aria-label="Server storage">
            <h3>Server storage</h3>
            <p>
              <strong>
                {readError || aboveReserve == null
                  ? "Reading unavailable"
                  : `${storageSize(aboveReserve)} above reserve`}
              </strong>
              {!readError && free != null && disk && (
                <span> ({storageSize(free)} free · {storageSize(disk.reserve_bytes)} reserve)</span>
              )}
            </p>
            {!readError && disk?.total_bytes != null && (
              <small>Volume total: {storageSize(disk.total_bytes)}. Shared disk space is not guaranteed to this site alone.</small>
            )}
            <small>Shared database total (all sites): {storageSize(data.database_bytes)}. Kept separate from this site&apos;s allowance.</small>
            <small>Original recordings stay protected in the archive ({storageSize(data.source_bytes)} catalogued) and do not count against this allowance.</small>
          </div>
        </div>
      )}
      {data && (data.pending_files > 0 || data.failed_files > 0) && (
        <p className="storage-warning-inline" role={data.failed_files > 0 ? "alert" : undefined}>
          {pluralCount(data.pending_files, "preview file")} waiting for removal ·{" "}
          {pluralCount(data.failed_files, "file")} with retry errors.
        </p>
      )}
      <div className="ops-line">
        {!readError && status.key === "site"
          ? <button type="button" className="ops-primary" disabled={busy} onClick={openCleanup}>Review cleanup options</button>
          : <button type="button" className="ops-refresh" disabled={busy} onClick={refresh}>Refresh storage</button>}
        <small>Original recordings stay protected in the archive.</small>
      </div>
    </section>
  );
}

export function StoragePanel({ site, zone, initialCamera = "" }:
  { site: string; zone: string; initialCamera?: string }) {
  const url = `/v2/sites/${site}/cache`;
  const cleanupSection = useRef<HTMLDetailsElement>(null);
  const cleanupLock = useRef(false);
  const resetLock = useRef(false);
  const [readError, setReadError] = useState("");
  const [data, setData] = useState<Cache>();
  const [preview, setPreview] = useState<CleanupPreview>();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  const [formVersion, setFormVersion] = useState(0);
  const [editingPolicy, setEditingPolicy] = useState<string>();
  const [cameras, setCameras] = useState<{ id: string; name: string }[]>([]);
  const [camera, setCamera] = useState(initialCamera);
  const [resetAction, setResetAction] = useState<ResetAction>("clear");
  const [resetReview, setResetReview] = useState<ResetReview>();
  const [rollingDraft, setRollingDraft] = useState<string>();
  const [expiredKeys, setExpiredKeys] = useState<string[]>([]);
  const workspaceActive = useWorkspaceActive();
  const policySignature = data ? JSON.stringify(data.policy) : undefined;
  const policyChanged = editingPolicy !== undefined && editingPolicy !== policySignature;
  useUnsavedWork("storage-retention", editingPolicy ? "Retention settings" : null);
  const rollingDays = Number(rollingDraft ?? data?.policy.rolling_days);
  const validRollingDays = Number.isInteger(rollingDays) && rollingDays >= 1 && rollingDays <= 365;
  const stamp = (value: string) => formatSiteDateTime(value, zone);

  useEffect(() => {
    const cleanupReview = preview;
    const cameraReview = resetReview;
    if (!cleanupReview && !cameraReview) {
      setExpiredKeys(previous => previous.length ? [] : previous);
      return;
    }
    const timers = [cleanupReview, cameraReview].flatMap(review => {
      if (!review) return [];
      const delay = Math.max(0, review.expires_at * 1000 - Date.now());
      return [setTimeout(() => setExpiredKeys(previous => [...previous, review.review_key]), delay)];
    });
    return () => timers.forEach(clearTimeout);
  }, [preview, resetReview]);

  useEffect(() => {
    if (!workspaceActive) return;
    let mounted = true;
    const controller = new AbortController();
    operationsApi<Cache>(url, "GET", undefined, controller.signal)
      .then((row) => {
        if (mounted) { setData(row); setReadError(""); }
      })
      .catch(() => {
        if (mounted && !controller.signal.aborted) {
          setReadError("Storage readings could not be refreshed. Try again.");
        }
      });
    return () => {
      mounted = false;
      controller.abort();
    };
  }, [url, version, workspaceActive]);

  useEffect(() => {
    if (!workspaceActive) return;
    let live = true;
    const controller = new AbortController();
    operationsApi<{ cameras: { id: string; name: string }[] }>(`/v2/sites/${site}`, "GET", undefined, controller.signal)
      .then(value => { if (live) setCameras(value.cameras); })
      .catch(reason => { if (live && !controller.signal.aborted) setError(String(reason)); });
    return () => { live = false; controller.abort(); };
  }, [site, workspaceActive]);

  async function act(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await task();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (policyChanged || busy) return;
    const form = new FormData(event.currentTarget);
    const rolling = form.get("rolling");
    const policy = {
      max_bytes: Math.round(Number(form.get("budget")) * MIB),
      max_age_days: Number(form.get("age")),
      crop_retention_days: Number(form.get("retention")),
      rolling_days: rolling ? Number(rolling) : null,
    };
    if (
      policy.rolling_days != null &&
      policy.rolling_days !== data?.policy.rolling_days &&
      !window.confirm(
        "This rolling window expires indexed footage according to its recording date. Older footage may stop appearing in search. Save this policy?",
      )
    )
      return;
    setPreview(undefined);
    void act(async () => {
      const latest = await operationsApi<Cache>(url);
      if (JSON.stringify(latest.policy) !== policySignature) {
        setEditingPolicy(policySignature);
        setData(latest);
        return;
      }
      const row = await operationsApi<Cache>(url, "PUT", policy);
      setEditingPolicy(undefined);
      setRollingDraft(undefined);
      setFormVersion(value => value + 1);
      setData(row);
      setVersion((value) => value + 1);
      setMessage(
        "Retention settings saved. Automatic cleanup runs every five minutes.",
      );
    });
  }
  function cleanup() {
    if (!preview || preview.expires_at * 1000 <= Date.now() || cleanupLock.current || busy) return;
    cleanupLock.current = true;
    const review_key = preview.review_key;
    setPreview(undefined);
    void act(async () => {
      try {
        const result = await operationsApi<Outcome>(url + "/cleanup", "POST", { review_key });
        setVersion((value) => value + 1);
        setMessage(
          `Cleanup finished. Expired ${pluralCount(result.evicted_segments, "segment")}, removed ${pluralCount(result.removed_crop_files, "preview file")}, and released ${storageSize(result.bytes_released)} of managed data.` +
            (result.crop_delete_errors > 0 ? ` ${pluralCount(result.crop_delete_errors, "file error")} — use Retry failed removals.` : ""),
        );
      } finally {
        cleanupLock.current = false;
      }
    });
  }
  function reviewReset(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setResetReview(undefined);
    void act(async () => setResetReview(await operationsApi<ResetReview>(
      url + "/camera-reset/preview", "POST", { camera_id: camera, action: resetAction },
    )));
  }
  function applyReset() {
    if (!resetReview || resetReview.expires_at * 1000 <= Date.now() || resetLock.current || busy) return;
    resetLock.current = true;
    const review_key = resetReview.review_key;
    setResetReview(undefined);
    void act(async () => {
      try {
        const result = await operationsApi<{ held: boolean; queued_files: number }>(
          url + "/camera-reset", "POST", { camera_id: camera, action: resetAction, review_key },
        );
        setPreview(undefined);
        setVersion(value => value + 1);
        setMessage(result.held
          ? "Camera index cleared and held. Playback remains available where original files are readable. Use Clear and rebuild to restore search coverage."
          : "Camera rebuild requested. It follows the site pause, available disk space and retention policy.");
      } finally {
        resetLock.current = false;
      }
    });
  }
  const affectedCameras = preview
    ? [...new Set(preview.examples.map(item => item.camera))]
    : [];
  return (
    <main className="archive-ops" aria-labelledby="storage-heading">
      <div className="ops-line">
        <h1 id="storage-heading">Storage</h1>
        <a href={`/registry?site=${site}#indexing`}>Background indexing</a>
      </div>
      <StorageReadiness data={data} readError={readError} busy={busy}
        refresh={() => {
          setError("");
          setPreview(undefined);
          setResetReview(undefined);
          setVersion(value => value + 1);
        }}
        openCleanup={() => {
          const section = cleanupSection.current;
          if (!section) return;
          section.open = true;
          section.querySelector("summary")?.focus({ preventScroll: true });
          section.scrollIntoView({ block: "start" });
        }} />
      <div aria-live="polite" aria-atomic="true">
        {message && <p className="storage-feedback" role="status">{message}</p>}
      </div>
      {error && <p role="alert">{error}</p>}
      {data && (
        <>
          <details className="storage-disclosure">
            <summary>Space details and forecasts</summary>
            <div className="ops-grid">
              <article className="ops-card">
                <h2>Search storage limit details</h2>
                <p>{storageSize(data.usage.vector_bytes)} in search features used to match people</p>
                <p>
                  {storageSize(data.usage.crop_bytes)} in{" "}
                  {pluralCount(data.usage.crop_count, "registered preview image")}
                </p>
                {data.usage.unmeasured_crops > 0 && (
                  <small>
                    {pluralCount(data.usage.unmeasured_crops, "older image")} awaiting measurement. Current usage is a lower bound.
                  </small>
                )}
                <p>
                  {data.usage.total_bytes > data.policy.max_bytes
                    ? "Above allowance"
                    : storageSize(data.capacity.remaining_bytes) + " left in the allowance"}
                </p>
                <small>
                  {data.capacity.estimated_days_to_limit == null
                    ? "Forecast unavailable: needs at least one day of increasing usage. Short demo archives cannot predict long-term growth."
                    : `Rough estimate: about ${pluralCount(data.capacity.estimated_days_to_limit, "day")} before the allowance fills at recent growth (assumes steady indexing and no cleanup).`}
                </small>
              </article>
              <article className="ops-card">
                <h2>Server storage details</h2>
                <strong>
                  {storageSize(data.volume.free_bytes)} free on the evidence volume
                </strong>
                <p>
                  {storageSize(data.volume.total_bytes)} total ·{" "}
                  {storageSize(data.volume.reserve_bytes)} free-space reserve
                </p>
                {data.volume.paused && (
                  <p role="status">
                    New indexing jobs pause until free space exceeds the reserve.
                  </p>
                )}
                <p>
                  {storageSize(data.database_bytes)} in PostgreSQL across all sites
                </p>
                <small>
                  Shared database totals include indexes and other sites&apos; records. Server disk space and the site allowance measure different things.
                </small>
              </article>
              <article className="ops-card">
                <h2>Saved reviews and maps</h2>
                <p>{storageSize(data.saved_metadata.journey_bytes)} in saved journey records</p>
                <p>{storageSize(data.saved_metadata.map_bytes)} in published map data</p>
                <small>
                  Saved reviews keep references to evidence. Preview images and recordings still follow their own retention rules.
                </small>
              </article>
              <article className="ops-card">
                <h2>Original recordings</h2>
                <strong>{storageSize(data.source_bytes)} catalogued in the archive</strong>
                <small>
                  Stored in the recorder or source folder. Original video is never deleted by search-data cleanup.
                </small>
              </article>
            </div>
          </details>
          <details className="storage-disclosure" id="retention-settings">
            <summary>How long to keep search data</summary>
            <form className="ops-card" key={formVersion} onSubmit={save}
              onChange={() => {
                setPreview(undefined);
                setEditingPolicy(previous => previous ?? policySignature);
              }}>
              <p>Set how much search data this site can keep and when it expires.</p>
              {policyChanged ? <p role="alert">Retention settings changed elsewhere. Your edits are still here. Reset the form to load the latest settings.</p> :
                editingPolicy && <p role="status">Unsaved retention settings</p>}
              {editingPolicy && <button type="button" disabled={busy} onClick={() => {
                setEditingPolicy(undefined);
                setRollingDraft(undefined);
                setFormVersion(value => value + 1);
              }}>Reset retention form</button>}
              <fieldset className="ops-fields" disabled={busy || policyChanged}>
                <div className="ops-line">
                  <label>
                    Index budget in MiB
                    <input
                      name="budget"
                      type="number"
                      min="64"
                      max="1048576"
                      step="any"
                      required
                      defaultValue={data.policy.max_bytes / MIB}
                    />
                  </label>
                  <label>
                    Days unused before index cleanup when over budget
                    <input
                      name="age"
                      type="number"
                      min="1"
                      max="365"
                      required
                      defaultValue={data.policy.max_age_days}
                    />
                  </label>
                  <label>
                    Days unused before previews and index expire
                    <input
                      name="retention"
                      type="number"
                      min="1"
                      max="365"
                      required
                      defaultValue={data.policy.crop_retention_days}
                    />
                  </label>
                  <label>
                    Keep footage searchable for this many days after recording
                    <input
                      name="rolling"
                      type="number"
                      min="1"
                      max="365"
                      value={rollingDraft ?? data.policy.rolling_days ?? ""}
                      onChange={event => setRollingDraft(event.target.value)}
                      placeholder="Off"
                    />
                  </label>
                </div>
                <p>Unused days count from the last time search data was used. The recording window counts from the footage date, even for recently used footage.</p>
                <p>{validRollingDays
                  ? `For example, a recording that ended before ${stamp(new Date(Date.now() - rollingDays * 86400_000).toISOString())} falls outside this window today.`
                  : "Leave the recording window blank to keep historic dates eligible."}</p>
                <button className="ops-primary">Save retention settings</button>
              </fieldset>
            </form>
          </details>
          <details className="storage-disclosure" id="storage-cleanup" ref={cleanupSection}
            open={initialCamera ? true : undefined}>
            <summary>Clean up search data</summary>
            <section className="ops-card" aria-label="Cleanup by retention rules">
              <h2>Clean up by retention rules</h2>
              <p>Review the saved retention rules before removing search features or previews.
                Cleanup removes searchable coverage until footage is re-indexed. Original videos stay protected in the archive.</p>
              {editingPolicy && <p role="status">Save or reset your retention edits to preview cleanup.</p>}
              <p>
                {pluralCount(data.pending_files, "preview file")} waiting for removal ·{" "}
                {pluralCount(data.failed_files, "file")} with retry errors
              </p>
              {data.last_cleanup && (
                <p>
                  Last cleanup {stamp(data.last_cleanup.ran_at)}
                  {" · "}
                  {pluralCount(data.last_cleanup.summary.evicted_segments, "segment")} expired
                  {" · "}
                  {pluralCount(data.last_cleanup.summary.removed_crop_files, "file")} removed
                  {" · "}
                  {pluralCount(data.last_cleanup.summary.crop_delete_errors, "file error")}
                </p>
              )}
              <div className="ops-line">
                <button
                  type="button"
                  disabled={busy || !!editingPolicy}
                  onClick={() => {
                    setPreview(undefined);
                    void act(async () =>
                      setPreview(
                        await operationsApi<CleanupPreview>(
                          url + "/cleanup-preview",
                        ),
                      ),
                    );
                  }}
                >
                  Preview cleanup
                </button>
                {data.failed_files > 0 && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void act(async () => {
                        const result = await operationsApi<Outcome>(
                          url + "/retry-removals",
                          "POST",
                        );
                        setPreview(undefined);
                        setVersion((value) => value + 1);
                        setMessage(
                          `Retried file removals. ${pluralCount(result.removed_crop_files, "file")} removed, ${pluralCount(result.crop_delete_errors, "error")}.`,
                        );
                      })
                    }
                  >
                    Retry failed removals
                  </button>
                )}
              </div>
              {preview && (
                <div className="ops-preview" aria-label="Cleanup review">
                  {expiredKeys.includes(preview.review_key) && <p role="alert">This preview expired. Preview cleanup again.</p>}
                  <h3>Cleanup review</h3>
                  <p>Affected intervals lose search coverage. Saved reviews remain, and links to removed previews may become unavailable. Cleared search data must be rebuilt from readable recordings — there is no undo.</p>
                  <p>Valid until {stamp(new Date(preview.expires_at * 1000).toISOString())}. If eligible footage changes, create a fresh preview.</p>
                  <dl className="storage-preview-summary">
                    <div>
                      <dt>Search coverage lost</dt>
                      <dd>{pluralCount(preview.vector_only_segments, "segment")} losing search features · {pluralCount(preview.expired_evidence_segments, "segment")} expiring images and index</dd>
                    </div>
                    <div>
                      <dt>Estimated space reclaimed</dt>
                      <dd>{storageSize(preview.estimated_managed_bytes_released)} of managed data (actual disk recovery can differ)</dd>
                    </div>
                    <div>
                      <dt>Affected cameras (sample)</dt>
                      <dd>{affectedCameras.length ? affectedCameras.join(", ") : "None"}</dd>
                    </div>
                    <div>
                      <dt>Original recordings</dt>
                      <dd>Protected — not modified or deleted</dd>
                    </div>
                  </dl>
                  <p>{pluralCount(preview.deletions_already_queued, "existing file removal")} waiting. Eligibility is revalidated on the server before cleanup.</p>
                  {preview.examples.length > 0 && (
                    <details>
                      <summary>See affected cameras and dates (up to 12 intervals)</summary>
                      <ul>
                        {preview.examples.map((item) => (
                          <li key={item.id}>
                            {item.camera} · {stamp(item.starts_at)} to {stamp(item.ends_at)} · {item.action}
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                  <div className="ops-line">
                    <button
                      type="button"
                      className="ops-primary"
                      disabled={busy || expiredKeys.includes(preview.review_key) || !!editingPolicy ||
                        !preview.vector_only_segments && !preview.expired_evidence_segments}
                      onClick={cleanup}
                    >
                      Confirm cleanup
                    </button>
                    <button type="button" disabled={busy} onClick={() => setPreview(undefined)}>
                      Cancel cleanup
                    </button>
                  </div>
                </div>
              )}
            </section>
            <section className="ops-card" id="camera-index-reset">
              <h2>Manage a camera index</h2>
              <p>Clear derived search data and previews for one camera. Original videos stay in place.
                Saved reviews and maps remain, though some linked evidence may become unavailable. Cleared data must be rebuilt from readable recordings.</p>
              <form className="ops-line" onSubmit={reviewReset}>
                <label>Camera
                  <select required value={camera} disabled={busy} onChange={event => {
                    setCamera(event.target.value);
                    setResetReview(undefined);
                  }}>
                    <option value="">Choose a camera</option>
                    {cameras.map(item => <option key={item.id} value={item.id}>{item.name}
                      {cameras.some(other => other.id !== item.id && other.name === item.name)
                        ? " · " + item.id.slice(0, 8) : ""}</option>)}
                  </select>
                </label>
                <label>Action
                  <select value={resetAction} disabled={busy} onChange={event => {
                    setResetAction(event.target.value as ResetAction);
                    setResetReview(undefined);
                  }}>
                    <option value="clear">Clear index and hold</option>
                    <option value="rebuild">Clear and rebuild</option>
                  </select>
                </label>
                <button disabled={busy || !camera}>Preview camera reset</button>
              </form>
              {resetReview && <div className="ops-preview" aria-label="Camera reset review">
                <h3>{resetReview.camera}</h3>
                {expiredKeys.includes(resetReview.review_key) && <p role="alert">This preview expired. Preview the camera action again.</p>}
                <p>{resetAction === "clear"
                  ? "Search coverage for this camera will be removed and held until you request a rebuild."
                  : "Search coverage for this camera will return as the rebuild finishes. Existing reviews can still have missing previews."}</p>
                <p>{pluralCount(resetReview.work_items, "work entry", "work entries")} affected · {storageSize(resetReview.estimated_bytes)} of managed data</p>
                {resetReview.first_recording && resetReview.last_recording && <p>
                  Recordings run from {stamp(resetReview.first_recording)} to {stamp(resetReview.last_recording)}.
                </p>}
                <p>{pluralCount(resetReview.recordings, "recording")} · {resetReview.unavailable} unavailable · {pluralCount(resetReview.saved_reviews, "potentially affected saved review")}</p>
                {resetReview.already_held && <p>This camera is held after an earlier clear.</p>}
                {resetReview.running > 0 && <p>{resetReview.running} running jobs will be stopped from publishing results.</p>}
                {resetReview.shared_requests > 0 && <p role="alert">
                  Finish or cancel the shared processing requests before clearing this camera.
                </p>}
                {resetAction === "rebuild" && <p>
                  {resetReview.eligible_seconds > 0
                    ? `About ${Math.max(1, Math.ceil(resetReview.new_work_seconds / 60))} min of processing on one worker.`
                    : "No readable recordings match the retention rules."}
                  {resetReview.eligible_seconds > 0 && resetReview.baseline_stages.length > 0 &&
                    " Estimate includes reference timings."}
                </p>}
                <p>Review expires at {stamp(new Date(resetReview.expires_at * 1000).toISOString())}.</p>
                <div className="ops-line">
                  <button type="button" className="ops-primary" onClick={applyReset}
                    disabled={busy || expiredKeys.includes(resetReview.review_key) || !!resetReview.shared_requests ||
                      resetAction === "rebuild" && !resetReview.eligible_seconds}>
                    {resetAction === "clear" ? "Confirm clear index" : "Confirm clear and rebuild"}
                  </button>
                  <button type="button" disabled={busy} onClick={() => setResetReview(undefined)}>Cancel reset</button>
                </div>
              </div>}
            </section>
          </details>
        </>
      )}
    </main>
  );
}
