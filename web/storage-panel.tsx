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
const MIB = 1024 ** 2;

export function StoragePanel({ site, zone }: { site: string; zone: string }) {
  const url = `/v2/sites/${site}/cache`;
  const [data, setData] = useState<Cache>();
  const [preview, setPreview] = useState<CleanupPreview>();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  const stamp = (value: string) =>
    new Date(value).toLocaleString(undefined, { timeZone: zone });

  useEffect(() => {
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
  }, [url, version]);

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
      const row = await operationsApi<Cache>(url, "PUT", policy);
      setData(row);
      setVersion((value) => value + 1);
      setMessage(
        "Retention settings saved. Automatic cleanup runs every five minutes.",
      );
    });
  }
  function cleanup() {
    if (!preview) return;
    void act(async () => {
      const result = await operationsApi<Outcome>(url + "/cleanup", "POST");
      setPreview(undefined);
      setVersion((value) => value + 1);
      setMessage(
        `Cleanup finished. Removed ${result.removed_crop_files} preview files and released ${storageSize(result.bytes_released)} of managed data.`,
      );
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
          setVersion((value) => value + 1);
        }}
      >
        Refresh storage
      </button>
      {data && (
        <>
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
              <p>{storageSize(data.usage.vector_bytes)} in vectors</p>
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
          <form className="ops-card" key={version} onSubmit={save}>
            <h2>Retention settings</h2>
            <fieldset className="ops-fields" disabled={busy}>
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
          <section className="ops-card">
            <h2>Cleanup</h2>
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
                disabled={busy}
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
                    <summary>See affected camera intervals</summary>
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
                    disabled={busy}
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
        </>
      )}
    </div>
  );
}
