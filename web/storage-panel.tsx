import { useWorkspaceActive } from "./workspace-active";
import { useEffect, useState, type FormEvent } from "react";
import { operationsApi, storageSize } from "./indexing-panel";
import "./archive-operations.css";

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

function StorageReadiness({ data }: { data: Cache }) {
  const disk = data.volume;
  const excess = data.usage.total_bytes - data.policy.max_bytes;
  const title = disk.paused ? "Indexing paused for low disk space" :
    disk.free_bytes === null ? "Disk space unavailable" :
    excess > 0 ? "Search data exceeds the site budget" : "Space available for indexing";
  return <section className="ops-card" aria-label="Storage readiness">
    <h2>{title}</h2>
    {disk.paused && disk.free_bytes !== null && <p>
      Free at least {storageSize(disk.reserve_bytes - disk.free_bytes)} on the evidence drive
      to reach the reserve. Indexing can resume once the drive has enough space.
    </p>}
    {disk.free_bytes === null && <p>Check the evidence drive connection and refresh storage.</p>}
    {excess > 0 && <p>
      This site uses {storageSize(excess)} more than its search budget.
      Review eligible data for cleanup or increase the budget under retention settings.
    </p>}
    {excess <= 0 && !disk.paused && disk.free_bytes !== null &&
      <p>{storageSize(data.capacity.remaining_bytes)} left in the site budget.
        The server has {storageSize(disk.free_bytes - disk.reserve_bytes)} above its reserve.</p>}
    <small>The site budget covers search data on the shared drive. These figures overlap.</small>
    <div className="ops-line">
      <a href="#retention-settings">Change retention</a>
      <a href="#storage-cleanup">Review cleanup</a>
    </div>
  </section>;
}

export function StoragePanel({ site, zone, initialCamera = "" }:
  { site: string; zone: string; initialCamera?: string }) {
  const url = `/v2/sites/${site}/cache`;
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
  const workspaceActive = useWorkspaceActive();
  const policySignature = data ? JSON.stringify(data.policy) : undefined;
  const policyChanged = editingPolicy !== undefined && editingPolicy !== policySignature;
  const stamp = (value: string) =>
    new Date(value).toLocaleString(undefined, { timeZone: zone });

  useEffect(() => {
    if (!workspaceActive) return;
    let mounted = true;
    operationsApi<Cache>(url)
      .then((row) => {
        if (mounted) setData(row);
      })
      .catch((reason) => {
        if (mounted) setError(String(reason));
      });
    return () => {
      mounted = false;
    };
  }, [url, version, workspaceActive]);

  useEffect(() => {
    if (!workspaceActive) return;
    let live = true;
    operationsApi<{ cameras: { id: string; name: string }[] }>(`/v2/sites/${site}`)
      .then(value => { if (live) setCameras(value.cameras); })
      .catch(reason => { if (live) setError(String(reason)); });
    return () => { live = false; };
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
    if (policyChanged) return;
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
      setFormVersion(value => value + 1);
      setData(row);
      setVersion((value) => value + 1);
      setMessage(
        "Retention settings saved. Automatic cleanup runs every five minutes.",
      );
    });
  }
  function cleanup() {
    if (!preview) return;
    const review_key = preview.review_key;
    setPreview(undefined);
    void act(async () => {
      const result = await operationsApi<Outcome>(url + "/cleanup", "POST", { review_key });
      setVersion((value) => value + 1);
      setMessage(
        `Cleanup finished. Removed ${result.removed_crop_files} preview files and released ${storageSize(result.bytes_released)} of managed data.`,
      );
    });
  }
  function reviewReset(event: FormEvent) {
    event.preventDefault();
    setResetReview(undefined);
    void act(async () => setResetReview(await operationsApi<ResetReview>(
      url + "/camera-reset/preview", "POST", { camera_id: camera, action: resetAction },
    )));
  }
  function applyReset() {
    if (!resetReview) return;
    const review_key = resetReview.review_key;
    setResetReview(undefined);
    void act(async () => {
      const result = await operationsApi<{ held: boolean; queued_files: number }>(
        url + "/camera-reset", "POST", { camera_id: camera, action: resetAction, review_key },
      );
      setPreview(undefined);
      setVersion(value => value + 1);
      setMessage(result.held
        ? "Camera index cleared and held. Playback remains available where the original files are readable."
        : "Camera rebuild requested. It follows the site pause, available disk space and retention policy.");
    });
  }
  return (
    <div className="archive-ops">
      <div className="ops-line">
        <h1>Storage</h1>
        <a href={`/registry?site=${site}#indexing`}>Background indexing</a>
      </div>
      <p>
        Manage the index and preview images on this server. Original recordings
        stay on their archive source.
      </p>
      {message && <p role="status">{message}</p>}
      {error && <p role="alert">{error}</p>}
      <button
        className="ops-refresh"
        disabled={busy}
        onClick={() => {
          setError("");
          setPreview(undefined);
          setVersion((value) => value + 1);
        }}
      >
        Refresh storage
      </button>
      {data && (
        <>
          <StorageReadiness data={data}/>
          <div className="ops-grid">
            <article className="ops-card">
              <h2>Managed search data</h2>
              <strong>
                {storageSize(data.usage.total_bytes)} of{" "}
                {storageSize(data.policy.max_bytes)} used
              </strong>
              <progress
                value={data.usage.total_bytes}
                max={data.policy.max_bytes}
                aria-label="Managed data budget"
              />
              <p>{storageSize(data.usage.vector_bytes)} in search features used to match people</p>
              <p>
                {storageSize(data.usage.crop_bytes)} in{" "}
                {data.usage.crop_count.toLocaleString()} registered preview
                images
              </p>
              {data.usage.unmeasured_crops > 0 && (
                <small>
                  {data.usage.unmeasured_crops.toLocaleString()} older images
                  awaiting measurement. Current usage is a lower bound.
                </small>
              )}
              <p>
                {data.usage.total_bytes > data.policy.max_bytes
                  ? "Above budget"
                  : storageSize(data.capacity.remaining_bytes) +
                    " left in the budget"}
              </p>
              <small>
                {data.capacity.estimated_days_to_limit == null
                  ? "Growth forecast needs at least a day of increasing usage."
                  : `${data.capacity.estimated_days_to_limit} estimated days before the budget fills.`}
              </small>
            </article>
            <article className="ops-card">
              <h2>Server disk</h2>
              <strong>
                {storageSize(data.volume.free_bytes)} free on the evidence
                volume
              </strong>
              <p>
                {storageSize(data.volume.total_bytes)} total ·{" "}
                {storageSize(data.volume.reserve_bytes)} free-space reserve
              </p>
              {data.volume.paused && (
                <p role="status">
                  New indexing jobs pause until there is enough free space.
                </p>
              )}
              <p>
                {storageSize(data.database_bytes)} in PostgreSQL across all
                sites
              </p>
              <small>
                Database size includes indexes and other records. Disk space and
                the managed data budget measure different things.
              </small>
            </article>
            <article className="ops-card">
              <h2>Saved reviews and maps</h2>
              <p>
                {storageSize(data.saved_metadata.journey_bytes)} in saved
                journey records
              </p>
              <p>
                {storageSize(data.saved_metadata.map_bytes)} in published map
                data
              </p>
              <small>
                Saved reviews hold links to evidence. Preview image and
                recording availability still follow their own retention rules.
              </small>
            </article>
            <article className="ops-card">
              <h2>Original recordings</h2>
              <strong>
                {storageSize(data.source_bytes)} available in the archive
                catalogue
              </strong>
              <small>
                The recorder or source folder holds this video. The managed
                index budget covers vectors and preview images.
              </small>
            </article>
          </div>
          <form className="ops-card" id="retention-settings" key={formVersion} onSubmit={save}
            onChange={() => {
              setPreview(undefined);
              setEditingPolicy(previous => previous ?? policySignature);
            }}>
            <h2>Retention settings</h2>
            {policyChanged ? <p role="alert">Retention settings changed elsewhere. Your edits are still here. Reset the form to load the latest settings.</p> :
              editingPolicy && <p role="status">Unsaved retention settings</p>}
            {editingPolicy && <button type="button" disabled={busy} onClick={() => {
              setEditingPolicy(undefined);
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
                  Unused index days before removal when over budget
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
                  Unused days before images and index expire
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
                  Rolling days from recording date
                  <input
                    name="rolling"
                    type="number"
                    min="1"
                    max="365"
                    defaultValue={data.policy.rolling_days ?? ""}
                    placeholder="Off"
                  />
                </label>
              </div>
              <p>
                Leave rolling days blank for historical archives. A rolling
                window expires older recordings from the index based on their
                footage dates.
              </p>
              <button className="ops-primary">Save retention settings</button>
            </fieldset>
          </form>
          <section className="ops-card" id="storage-cleanup">
            <h2>Cleanup</h2>
            <p>Review the saved retention rules before removing search features or previews.
              Cleanup can reduce search coverage. Original videos stay in the archive.</p>
            {editingPolicy && <p>Save or reset your retention edits to preview cleanup.</p>}
            <p>
              {data.pending_files} preview files waiting for removal ·{" "}
              {data.failed_files} with retry errors
            </p>
            {data.last_cleanup && (
              <p>
                Last cleanup{" "}
                {new Date(data.last_cleanup.ran_at).toLocaleString(undefined, {
                  timeZone: zone,
                })}
                {" · "}
                {data.last_cleanup.summary.evicted_segments} segments expired
                {" · "}
                {data.last_cleanup.summary.removed_crop_files} files removed
                {" · "}
                {data.last_cleanup.summary.crop_delete_errors} file errors
              </p>
            )}
            <div className="ops-line">
              <button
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
                        `Retried file removals. ${result.removed_crop_files} removed, ${result.crop_delete_errors} errors.`,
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
                <h3>Cleanup review</h3>
                <p>Valid until {stamp(new Date(preview.expires_at * 1000).toISOString())}.
                  If eligible footage changes, create a fresh preview.</p>
                <p>
                  {preview.vector_only_segments} indexed segments eligible for
                  vector removal.
                </p>
                <p>
                  {preview.expired_evidence_segments} segments eligible for
                  image and index expiry.
                </p>
                <p>
                  {storageSize(preview.estimated_managed_bytes_released)}{" "}
                  estimated managed data released. Actual disk recovery can
                  differ.
                </p>
                <p>
                  {preview.deletions_already_queued} existing file removals
                  waiting. Eligibility is checked again before cleanup.
                </p>
                {preview.examples.length > 0 && (
                  <details>
                    <summary>See up to 12 affected camera intervals</summary>
                    <ul>
                      {preview.examples.map((item) => (
                        <li key={item.id}>
                          {item.camera} · {stamp(item.starts_at)} to{" "}
                          {stamp(item.ends_at)} · {item.action}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
                <div className="ops-line">
                  <button
                    className="ops-primary"
                    disabled={busy || !!editingPolicy ||
                      !preview.vector_only_segments && !preview.expired_evidence_segments}
                    onClick={cleanup}
                  >
                    Run cleanup
                  </button>
                  <button disabled={busy} onClick={() => setPreview(undefined)}>
                    Close review
                  </button>
                </div>
              </div>
            )}
          </section>
          <section className="ops-card" id="camera-index-reset">
            <h2>Manage a camera index</h2>
            <p>Clear derived search data and previews for one camera. Original videos stay in place.
              Saved reviews and maps remain, though some linked evidence may become unavailable.</p>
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
              <p>{resetReview.work_items} work entries affected · {storageSize(resetReview.estimated_bytes)} of managed data</p>
              {resetReview.first_recording && resetReview.last_recording && <p>
                Recordings run from {stamp(resetReview.first_recording)} to {stamp(resetReview.last_recording)}.
              </p>}
              <p>{resetReview.recordings} recordings · {resetReview.unavailable} unavailable · {resetReview.saved_reviews} potentially affected saved reviews</p>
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
                  disabled={busy || !!resetReview.shared_requests ||
                    resetAction === "rebuild" && !resetReview.eligible_seconds}>
                  {resetAction === "clear" ? "Confirm clear index" : "Confirm clear and rebuild"}
                </button>
                <button type="button" disabled={busy} onClick={() => setResetReview(undefined)}>Cancel reset</button>
              </div>
            </div>}
          </section>
        </>
      )}
    </div>
  );
}
