# M15 archive workspace

The local V2 browser opens at `/`. Choose a site in the top bar. The
latest available recording start date is selected in the site's time zone.
Use **Latest** to return to it after changing the date or minute.
The cards show recorded previews. The minute filter includes clips that
overlap that minute. Expand a card to choose an individual recording.

## Operator walkthrough

1. Open **Setup**. Create a site, name locations and cameras, and map the
   recorder channels to their folders under the permitted archive mount.
   Use [discovery](discovery.md) to scan, preview and register finalized
   files. A web viewer login alone does not provide access to recordings.
2. Review **Camera map** for transitions and overlapping views. Edit and
   publish the site graph in Setup. A connection is a configured possibility.
3. Open **Coverage**. Expand each camera for precise intervals, source issues
   and the compatible tracking, appearance and semantic stages. The strip
   shows catalogue intervals. Gaps can include uncatalogued footage.
4. Open **Search**. Review the proposed cameras, time, missing seconds,
   reuse and processing estimate. Edited times use the browser time zone.
   Confirm the scope before starting. Keep the native V2 worker running.
5. Pause, resume or cancel an ongoing investigation. **History** lists
   submitted searches in pages of 25. Review retrieves results using current
   cached features. Expired analysis may require a new plan. Rankings and
   possible journeys are suggestions for visual review. Preliminary results
   can change as more jobs finish.
6. Choose **Play footage** to see a silent 15-second clip starting up to
   five seconds before a result. Earlier and Later move one clip at a time.
   Use the recording position slider and Jump to seek within longer files.
   Open **Legacy recordings** for the previous session and upload workflow.
7. Manage [background schedules](continuous_archive_indexing.md) in Setup. **Storage**
   shows the [cache policy](cache_lifecycle.md), payload usage, forecast
   and pending file removals. Saving changes affects automatic maintenance.
   Manual cleanup uses the saved policy.

## Server boundaries

The site routes include GET `/archive?day=YYYY-MM-DD`, GET
`/archive/{revision}/playback?offset=7&seconds=15` (or `poster=true`)
and GET `/investigations?offset=0`. The server accepts a current revision ID,
checks the local folder, mapped channel and registered signature and limits
each request to 30 seconds within the recording. PyAV decodes from a keyframe
and encodes H.264 in memory. Poster responses contain one JPEG. No camera
paths are accepted from the playback client. Compose keeps the source
read-only and grants write access under artifacts only to v2_media.

This workspace assumes the trusted local installation. M16 covers user
permissions and packaging. Day browsing checks up to 20,000 recordings.
Large or slow mounted shares and concurrent transcoding need deployment
measurements. Historical search results depend on available media and worker
access. The camera map lists configured links without estimating floor-plan
coordinates. Supported prompt types remain those enabled by the planner.

## Development evidence

The local Chrome preview showed eight cameras on 25 December 2026.
Reopening the red jacket search for 12:40–12:41 in Asia/Kolkata showed
four seconds of missing footage per camera. The Camera 7 result at 12:40:56
opened a 13-second clip starting at 12:40:51 and playback advanced in Chrome.
The preview retained 24 completed jobs. These observations cover cached
search and playback. A fresh installation, long-running pause/resume and
cleanup under storage pressure still need end-to-end operator verification.
