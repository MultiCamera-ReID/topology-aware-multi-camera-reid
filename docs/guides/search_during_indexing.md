# U1 verification · Search during indexing

Local Windows CPU test, 30 December 2026. Scope is concurrent availability on a small archive. These measurements do not establish identification accuracy, monthly capacity or a response-time guarantee.

## Reproduce

1. Use the [local installation guide](local_installation.md) with a fresh disposable state and two Sequence 1 recordings. Prepare an already searchable six-second Camera 0 clip and a separate 65-second Camera 1 clip. Give both the same start, 24 December 2026 at 12:46:04 India time. Keep original recordings read-only.
2. Register Camera 0 first and wait for all three stages. Import Camera 1. At each stage, query the six-second window for “a person wearing a white shirt”. Check the results endpoint, not just the search plan. The old combined loop waits for an entire stage before checking for searches.
3. On the candidate, repeat text, photo and combined modes twice per stage. Use a local person crop with full-image selection and a new photo reference for each request. Time each new request from preparation through results, verify nonempty results and inspect pickup times in the backend logs. Record process CPU time and peak working set.
4. During tracking, pause scheduling, search before the current job finishes and resume. In a browser, stop waiting and retry the same review. After indexing finishes, stop only the test worker, wait for contact to expire and submit another search. Restart the worker and retry the same request. Never stop an active production installation for this exercise.

## Results

| Measurement | Previous combined loop | U1 combined worker |
|---|---|---|
| Text requests during the three stages | 3 of 3 failed with HTTP 503 in about 5 s | 6 of 6 returned sightings |
| Photo and combined queries | Not measured | 6 of 6 per mode returned sightings |
| End-to-end time, 18 requests | No successful comparison | 1.56–3.86 s, average 2.70 s |
| First clip import submission to ready | 67 s | 96 s |
| Second clip import submission to first tracking observation | 10 s | 11 s |
| Second clip import submission to all stages complete | 134 s | 155 s |
| Worker peak working set | 1,647 MiB | 1,620 MiB |
| Worker process CPU time at sampling | 538 s | 669 s |

All 18 trial searches returned 20 sightings each. Across 26 measured handoffs including the pause and browser checks, average pickup was 107 ms and the maximum was 232 ms. Combined requests use two handoffs. The extra search during pause returned 20 sightings in 2.25 s. Edge verified Stop waiting → Retry review → Lock person available using a delayed first browser request. The worker finished both clips without requiring reindexing.

The 65-second clip took 21 s longer while serving the trial queries. The trials differed in successful query volume and other host activity, including the eight-camera preview, unit tests and a build. CPU values are cumulative process seconds across cores at different sampling times. They are not utilization percentages. Recheck timing under controlled conditions in U3 and at full scale in D3.

With only the isolated worker stopped, the API returned 503 with no recent contact. The same submitted search succeeded after restart without resubmission. Its cold text request returned 20 sightings in 14.25 s. The first photo request took 9.30 s and the subsequent combined request took 2.69 s. All six indexing jobs were complete on attempt one.

## Design and limits

The installed process now has one dedicated interactive polling thread plus the indexing loop. Each has a separate HTTP client. Cold loads share a lock and inference shares frozen encoders. Polling only between smaller indexing batches would still leave model loading, video decoding and uploads as gaps in service. An additional independent process would require its own model memory. Those alternatives were considered, not separately benchmarked.

The API keeps its three-request handoff limit. A worker that is already serving a query can take up to 20 s to claim another. An unclaimed request without competing work still fails after 5 s. Contact history helps distinguish busy from missing workers. Browser cancellation releases the waiting request, but inference already underway may finish. One operator issuing successive searches was tested. Dedicated multi-user capacity remains to be measured.
