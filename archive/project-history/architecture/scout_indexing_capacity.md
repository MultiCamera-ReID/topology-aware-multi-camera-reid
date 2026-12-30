# R7c scheduled indexing on Sequence 1

The registered eight-camera preview site ran a fixed batch on 27 December 2026. It used the existing index for cameras 0 and 7. The requested 25 December 12:55–12:57 Asia/Kolkata interval intersects the 12:55–13:00 segment on every camera. The scheduler covers whole segments. The requested 16 camera-minutes therefore cover 40 indexed camera-minutes, including 30 newly processed minutes. This measures a mixed-cache run on the preview site.

| CPU measurement | Result |
|---|---:|
| Schedule creation to last completion (UTC 07:20:14.364 to 08:00:18.090) | 2,403.73 s |
| Fresh tracking, appearance and semantic jobs | 18 completed, 0 failures |
| Fresh attempt seconds for cameras 1 through 6 respectively | 326.00, 289.66, 365.28, 361.99, 322.19, 724.12 |
| New camera-hours per elapsed hour | 0.749 |
| New appearance and semantic vectors | 1,228 and 2,871 |
| New PostgreSQL embedding payload | 12,183,564 bytes |
| New JPEG payload | 8,163,623 bytes |
| Combined payload per new camera-hour | 38.81 MiB |

The first database size sample was 79,625,239 bytes at 07:21:09 UTC, after scheduling and before the first new tracking completion. The final sample was 102,464,535 bytes. The observed increase of 22,839,296 bytes includes shared database activity and allocation overhead. The PostgreSQL temporary byte counter held at 297,279,488 between 07:25:28 and completion. Earlier temporary writes and peak host scratch usage remain unknown. Keep capacity headroom for indexes, filesystem allocation and temporary space.

After a rolling restart of the native CPU worker, the same preview returned 24 cached, zero shared and zero new jobs. The ordered SQL report including work IDs and attempts had the same SHA-256 before and after restart. All 3,971 JPEG paths matched their recorded lengths in both checks. The preview confirms reuse without submitting duplicate schedules.

## Reproduce

From the repository root with the preview running, inspect the interval. Review coverage, existing work and segment boundaries before supplying the returned key with `--review-key` to submit a new batch. For a subset replace `--archive-day` with explicit camera UUIDs.

```powershell
.venv-main/Scripts/python.exe -m scripts.processing.bounded_indexing_schedule 1c239d67-8175-4d63-a8c0-9b4db5de2f4a 2026-12-25T12:55:00 --archive-day
Get-Content scripts/processing/indexing_capacity.sql | docker exec -i personreid-local-postgres-1 sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -At -v site=1c239d67-8175-4d63-a8c0-9b4db5de2f4a -v start=2026-12-25T07:25:00Z -v stop=2026-12-25T07:27:00Z'
```

The SQL report uses UTC boundaries. Check that each camera has one schedule for the interval. Count new segment duration only once via the tracking stage. Recheck the preview after restart and compare work signatures and evidence sizes. Repeat on the full showcase for final acceptance.
