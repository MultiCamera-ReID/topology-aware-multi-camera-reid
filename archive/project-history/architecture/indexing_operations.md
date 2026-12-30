# R6a indexing and storage operations

## Operator workflow

Open **Setup**, connect the archive folder, review the camera mapping, and register the recordings. Use **Cameras** to check playback. Registration makes video available for viewing. To make it searchable, open **Background indexing**.

Choose the site cameras and either a fixed historical range or a continuous schedule. Dates use the site's time zone. **Review indexing** shows readable recording time, searchable time, gaps, reused work and an estimate of new work. **Start background indexing** applies the reviewed selection for every camera in one transaction. If another operator starts a conflicting schedule or the reviewed coverage changes, review it again. Finished schedules stay in the history and the same camera can receive another schedule.

The schedule cards show queued and running jobs, failed jobs, the oldest outstanding segment and completion. Worker presence is based on claims and lease renewals in the last two minutes. It refreshes after the worker contacts a restarted API. Pause, resume and remove schedules from the same screen. Continuous schedules pick up finalized files registered later by the archive discovery process.

Search uses index coverage for the requested date and cameras. You can search the available portions or open indexing from the empty-coverage message. Search and person investigations create zero video-processing jobs.

## Storage and retention

Storage shows registered source bytes, logical vectors and registered JPEG bytes, saved review and map metadata, the database size across sites, and free space on the API's evidence volume. These figures measure different things. The database total includes its indexes and tables. The evidence volume reading does not include estimates of capacity on a separate recorder or PostgreSQL volume.

New crops record their size when the worker writes them. Earlier crops are measured in bounded maintenance batches. Storage marks the totals as a lower bound while older records await measurement. Pending removals and failures are listed separately. Disk free space also reflects temporary and unmanaged files.

The optional rolling window expires derived records by the recording date. Leave it off for a historical showcase. The idle and budget settings also affect retention. The preview keeps its existing settings and rolling expiry is off. A live seven-day window is a pilot configuration and may narrow further under storage pressure. Originals stay under the recorder's policy.

Use **Preview cleanup** to see the affected segment counts, sample camera intervals and estimated managed bytes. Running cleanup rechecks eligibility, skips paused work, shared work and protected reads, and records the outcome. File removals drain in small transactions and use backoff after failures. Retry failed items from Storage. Reviewed journey metadata keeps its own expiry. Preview images and recordings follow their existing evidence policy.

The default evidence-volume reserve is 1 GiB through `ARCHIVE_INDEX_RESERVE_BYTES`. When free space falls below the reserve, new video claims wait and resume when space is available. Search and read access remain available. Tune the reserve against the actual deployment volumes.

## Local verification

- Updated the preview through migration `0019_archive_media_sizes`. The full browser walkthrough covered Cameras, Coverage, History, Camera Map, Setup, Storage and Search. Chrome also verified the Setup schedule flow with New York browser time and a Kolkata site, plus Storage at 390 pixels.
- Registered two disposable 12-second clips derived from the local Sequence 1 footage. The browser reviewed and scheduled them together. Both completed all three feature stages. An ongoing schedule detected a newly finalized eight-second clip. It queued no work while paused, then indexed the clip after resume. All nine attempts for the 32 camera-seconds took 57.89 seconds of CPU worker time. This is a small functional sample.
- On the disposable site, cleanup preview and execution agreed on two expired segments. Cleanup removed 56 JPEGs and released 372,664 managed bytes. A paused request retained all three stages. Original clip checksums matched before and after. A bad file locator backed off while a valid item was removed. The pressure test blocked a new worker claim before database access and resumed eligibility above the reserve.
- The eight-camera site's Storage summary and cleanup preview took 0.074 and 0.107 seconds in one local check after accounting reconciliation. The browser's eight-camera search reused 24 feature jobs and served result images with zero new video jobs.
- Exact cached retrieval can split larger approved scopes by actual segment count, then merge the per-slice top tracks with a stable order. The real two-camera test matched unsplit results for relevance, earliest and latest. Appearance descriptors are fetched for the final shortlist. The 20,000-segment planning guard still applies.
- The focused Python suite passed 26 tests. TypeScript and the production build passed.

## Deployment qualification

The preview validates the operating controls on short files. A dedicated 24-camera service still needs representative saturation and live tests, verified storage and backup headroom, a supported retention window and accuracy checks. The 72-hour building soak, approximate retrieval and packed crop storage depend on those measurements. The manual-map and offline showcase workflows can proceed independently.
