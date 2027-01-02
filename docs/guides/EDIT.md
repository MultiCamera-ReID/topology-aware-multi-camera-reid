# Project V2 product revision log

**Current review · 30 December 2026** — [M16 operator findings](#m16-operator-findings) cover EDIT-059 through EDIT-069. The [release tracker](../architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md#m16-operator-improvements) defines implementation order and sign-off. This log holds the detailed acceptance criteria.

**Earlier review · 28 December 2026** — [Operator review before M16](#operator-review-before-m16) consolidates both walkthroughs in EDIT-028 through EDIT-040. The owner reviewed these entries for the [R10 implementation plan](../../archive/project-history/architecture/operator_experience_revision_plan.md). EDIT-025 through EDIT-027 record the preceding fixes.

[First-time use and image search](#first-time-use-and-image-search) covers EDIT-020 through EDIT-024. The new Setup layout replaces the shortcut instructions in EDIT-013. The new search inputs extend EDIT-007. The underlying indexing, map approval, storage and journey controls remain in scope.

[Operator experience after R7e](#operator-experience-after-r7e) covers EDIT-012 through EDIT-019. Those decisions still take precedence over earlier entries on manual indexing, map updates and using a published map during search. The earlier order below applies only to EDIT-001 through EDIT-011.

See the [R8 implementation plan](../architecture/archive_platform_implementation_plan.md#r8-operator-experience-and-archive-controls) for EDIT-012 through EDIT-019. The [full roadmap](../architecture/archive_platform_implementation_plan.md) also covers EDIT-001 through EDIT-011 and the final milestones.

This document records agreed changes to the current product. It is the working list for the next product revision. Add new points here as they are clarified. Keep each point specific enough to turn into design and implementation work.

The current implementation is described in [Current Product Review](CURRENT_PRODUCT_REVIEW.md). Items here record the desired direction. They do not mean the code has already changed.

## Agreed decisions

### EDIT-001 | Separate SCOUT data by purpose

**Status:** Agreed direction. Full dataset and timestamp coverage still need verification when provided.

Schedule CLIP-ReID fine-tuning in M17, after M16 deployment acceptance and before final held-out scoring. Use the base encoder for development and the R7 showcase rehearsal.

Keep the original SCOUT dataset intact. Before creating derived crops, videos or evaluation results, make and preserve a versioned manifest that identifies each source sequence, camera, frame interval, timestamp interval and intended use.

| Data partition | Intended use | Rule |
|---|---|---|
| Sequence 1 training portion | Fine tune the appearance model | Training data only. Keep identity and source provenance in the manifest. |
| Sequence 1 validation portion | Select checkpoints and training settings | Use for model selection. Do not report it as independent final testing. |
| Sequence 1 held-out test portion | Final model and system evaluation | Keep untouched during fine tuning and implementation tuning. Run the agreed evaluation after model and settings are fixed. |
| Sequence 2 | Full multi-camera product showcase | Use separate from model training. Verify all intended camera folders and real timestamp coverage before building showcase media. Label showcase results as demonstrations, not independent accuracy measurements. |

The existing Sequence 1 pilot split in [scout_pilot.md](../../archive/project-history/planning/scout_pilot.md) and [clipreid_finetuning.md](clipreid_finetuning.md) is a starting point, not yet a verified 25-camera split. Its current training, validation, test and faculty windows use cameras 0–7. The local copy at `C:\Users\fayas\SCOUT_local` has a partial Sequence 2 extraction. Do not assume it contains all cameras or a complete Sequence 2 showcase.

The present video conversion helper assumes consecutive frame numbers and a fixed frame rate. Add or choose a conversion path that follows SCOUT timestamps and preserves missing-time gaps. Do not create apparently continuous footage across real gaps. Register the generated files under a single archive root, with explicit camera-folder mappings and clock configuration.

**Acceptance evidence to collect:** full camera inventory for both sequences; timestamp and frame coverage per camera; manifest digest; split boundary and identity leakage checks; conversion checks for timing gaps; resulting file inventory; and a successful archive registration and playback check for the showcase.

## PersonReId revision scope

**EDIT-002 through EDIT-011 are requested changes against the M15 implementation.** They are recorded for design and development. Each entry describes the requested experience and a way to check it. Technical recommendations and suggested defaults are proposals until adopted. The [current product review](CURRENT_PRODUCT_REVIEW.md) remains the reference for what works today.

The intended operator workflow is to connect an archive once, recognize the cameras and their locations, build a site map, search a time window, lock a likely match and review the person's journey against footage before exporting it.

| ID | Area | Requested outcome |
|---|---|---|
| EDIT-002 | Navigation | Show PersonReId and remove the Legacy recordings shortcut. |
| EDIT-003 | Installation | Configure cameras, locations and recording dates from an archive root. |
| EDIT-004 | Setup | Manage cameras, assignments and locations in one place. |
| EDIT-005 | Cameras | Play synchronized previews from the start and edit locations on the cards. |
| EDIT-006 | Coverage and History | Preserve both current experiences. |
| EDIT-007 | Search | Set time and location beside the prompt or inside a clarification. |
| EDIT-008 | Camera map | Build and edit a site graph visually in the map tab. |
| EDIT-009 | Camera map automation | Optionally generate and update a graph from continuous indexing evidence. |
| EDIT-010 | Storage | Explain space, retention and cleanup in everyday language. |
| EDIT-011 | Person investigation | Lock a result, trace sightings across the chosen time window and export the map. |

### EDIT-002 | Navigation and product name

Replace the top-left SCOUT wordmark with **PersonReId**, preserving that capitalization. Remove **Legacy recordings** from the bottom-left navigation. Keep Cameras, Coverage, Search, History, Camera map, Setup and Storage accessible. Use SCOUT when referring to the research dataset.

**Scope check.** The request concerns the visible shortcut. Deleting historical recordings, removing backend routes and retiring the older tools would be separate decisions. Check both desktop and compact navigation, including the link that currently moves to the top on narrow screens.

### EDIT-003 | Configure the archive during installation

Today the operator creates cameras and channel assignments before scanning mapped folders. The revised installer should start with **one accessible archive root** and automatically prepare the camera inventory, recording dates, times and locations wherever the folder and filename conventions support it.

1. Select the server folder or mounted share, confirm the site and time zone, and check that the backend and processing worker can read the same files. Explain which machine needs folder access. A browser login to a recorder alone does not expose its archive.
2. Inspect nested folders and filenames for recorder, channel, camera name, location, date and start time. Support both camera-first and date-first layouts. Group repeated daily folders under the same camera. Keep identical channel numbers on separate recorders distinct.
3. Present a preview table with sample file, proposed camera, location, recording interval, time zone, first frame and any issue. Allow a correction to apply to similar files. For example, mapping `NVR-A/CH01` to Main Gate once should cover every date under that channel.
4. Automatically populate clear matches. Ask for missing location names, ambiguous dates, unknown time zones, invalid clocks and conflicting camera assignments. A modification date alone is insufficient evidence of capture time. Keep unresolved items visible and allow the operator to finish the remaining setup later.
5. Save the mapping rules, create or reuse the site records, inspect finalized recordings, register their intervals and show counts of ready, skipped, conflicting and unreadable files. Show progress and allow interrupted registration to resume without creating duplicate cameras.
6. Offer the Camera map step during installation using the same editor as EDIT-008. Explain fixed archive and continuous indexing schedules and give access to the storage settings. Show usable coverage and let the installer play a sample before handing over the system.

**Recommended behaviour for new footage.** Reuse the saved mappings to discover new finalized files periodically, with a manual rescan option. Wait until a file has finished writing. Detect replacements, missing files and disconnected shares without erasing history. Flag new or ambiguous channels for review. This fills a current gap where continuous indexing only sees recordings already registered in the catalogue.

**Keep the stages clear.** Discovering and registering video establishes what exists and when. Indexing runs the AI. Operators can browse registered footage while indexing is underway. Search uses completed intervals.

**Completion check.** A fresh site with two recorders, nested dates and repeated channel numbers can be configured from one root. Correct one ambiguous mapping, rescan and add a new day. Existing camera IDs and manual names survive. Newly finalized files appear once, with the correct local times and playable previews. Report unresolved mappings explicitly.

### EDIT-004 | Setup manages cameras and locations

Move all graph creation, relationship forms, travel settings and publishing out of Setup into **Camera map**. Keep source management, discovery and background indexing accessible in Setup. Give the main area to the camera and location inventory.

- Show each camera's editable name, recorder and channel, assigned location or **Unassigned**, and whether its recording source is accessible. Distinguish a missing location from an offline source.
- Support searching the camera list, filtering unassigned cameras, assigning or changing a location and creating a location without leaving the workflow.
- Show all locations, including those with no cameras, their parent areas and corresponding cameras. Allow renaming and moving locations. Make them immediately available in the Cameras cards, Search filters and Camera map editor.
- Use stable IDs. Changing one camera's assignment must not rename a location shared by other cameras. Show affected cameras before renaming a shared location.

**Completion check.** Create a Lobby location, assign two cameras, move one to Reception from its camera card and reopen Setup. Both assignments, the map labels and the search location choices agree. No topology form remains in Setup.

### EDIT-005 | Synchronized previews and location editing on Cameras

Replace the wall of still posters with moving previews of the registered recordings. Start the cameras together from the beginning of the selected footage. Keep the camera name, time, day and minute selection, name filter, interval details and individual playback accessible.

**Recommended playback rules**

- Use one shared clock in the site's time zone. Start at the earliest playable instant for the selected day, or the selected minute when supplied. Respect real start offsets. Starting every file at its own second zero would misalign the cameras.
- Start muted, with a visible **Play all** fallback if autoplay is blocked. Provide shared pause, resume, seek and restart controls and show the current archive time. Expanding a view and returning should retain the common position.
- If A starts at 09:00 and B starts at 09:02, B shows its next available time for the first two minutes. At 09:02 A is two minutes in and B starts. Mark gaps, failed loads and missing recordings separately. Resume at the next covered interval without moving the other cameras.
- Use lower resolution previews and limit concurrent decoding on modest machines. If a large grid needs paging, explain the limit and bring newly visible cameras to the common time. Measure playback drift, startup time and resource use on the showcase machine before promising a camera count.

Under every tile, replace the passive **Location unassigned** text with **Assign location** or an editable assigned name. Offer existing locations and inline creation. Support changing the assignment and explicitly renaming a shared location, with save, cancel and failure feedback.

**Completion check.** Open a day with staggered starts, a missing interval and consecutive files. Play, pause, seek across file boundaries and restart. Compare displayed camera timestamps with source timestamps. Edit a location and confirm it persists after reload without resetting playback during the edit.

### EDIT-006 | Keep Coverage and History as they are

Archive coverage and Search history require no redesign in this revision. Preserve the existing coverage strips, interval and stage details, filters and playback. Preserve history ordering, pagination, status, progress and Review links. Existing investigations should still reopen with their original scope and existing availability or expiry messages.

**Completion check.** Compare both pages with the M15 baseline using existing records and newly registered footage. Confirm that the shared navigation changes and new search controls do not break either workflow.

### EDIT-007 | Complete a search without rewriting the prompt

Place **Set date and time** and **Set location** next to **Plan this search**. Provide the same controls inline next to a proposed search clarification. Both entry points edit one shared set of choices. Keep the English prompt visible and editable.

**Example interaction**

1. The operator enters “A person wearing a jacket” and selects **Plan this search**.
2. The proposal asks “What date or time window should I search?” with **Set date and time** beside the question. The operator picks a day and 09:00–09:30. Show the site time zone.
3. The operator can select **Set location** and choose Lobby, add another location or keep all cameras. If a named place is ambiguous or unknown, show the location picker beside that clarification.
4. Show the original text with removable selections for date, time and location. Rebuild the proposal with those choices. Display the resolved cameras, any neighbouring cameras added by topology, coverage gaps and processing estimate.
5. The operator can edit the choices or continue with **Start archive search**. Selecting a date or answering a clarification alone should never start processing.

**Recommended implementation.** Pass time and location as structured values alongside the original text. Resolve location IDs for the active site. Support date ranges, overnight windows, explicit start and end times, multiple locations and a choice between exact area and nearby cameras. Show an explicit choice if the prompt and picker disagree. Preserve unchanged selections through follow-ups. Recalculate the plan when scope changes and prevent submission of stale estimates. Keep optional location unrestricted when omitted.

**Completion check.** A prompt without a time can become executable entirely through the inline picker. Setting the same fields before planning yields the same camera set and time interval. Check conflicting dates, invalid ranges, unknown places, no footage, different browser and site time zones, and removing a filter.

### EDIT-008 | Build and edit the camera map visually

Replace the read-only connection cards with a complete node and edge editor in **Camera map**. An operator who understands the building should be able to sketch an approximate map during installation and improve it later. Manual editing must be available during Setup before footage analysis starts.

| Part of the screen | Operator actions |
|---|---|
| Camera and location list | Search for cameras, browse by location, see unplaced cameras and drag cameras or a location with its cameras onto the canvas. |
| Map canvas | Position cameras, label areas, connect cameras, move nodes, pan, zoom, fit the graph and select a connection. Show names and arrows with a clear legend. |
| Connection editor | Choose one-way travel, travel in both directions or overlapping views. Edit direction, estimated travel time, uncertainty and notes. Remove a connection without deleting a camera. |
| Review and save | Undo or redo edits, save a draft, review changes, publish a revision and restore an earlier layout or graph as a new revision. Flag isolated cameras and contradictory routes. |

**How a rough map should work.** A node represents a registered camera. A location groups cameras and gives searches meaningful names. An edge describes a possible movement or a shared field of view. A camera's position on a sketch should not imply a measured distance, travel time or connection. Allow a connection with unknown timing and apply timing evidence only when available. Directional travel in both directions can have different times. Existing topology forms and validation will need to support this distinction.

**Example.** Place Gate, Lobby and Stairs in order. Connect Gate → Lobby and Lobby → Stairs. Add a second Lobby camera with overlapping coverage. A search near Lobby can include neighbouring views. After retrieval, timing can help judge whether two sightings fit the route. A missing link represents uncertainty. It should not silently exclude an otherwise plausible sighting from a wider investigation.

**Implementation impact.** Reuse the existing site camera IDs, graph validation and immutable revisions. Persist the visual layout and location grouping, which the current site edge list lacks. Open existing graphs with an initial layout. Keep layout changes independent of travel evidence. Existing search requests retain the graph version they used.

**Completion check.** Starting with an unindexed archive, an operator can draw, edit, save, reopen and publish the example entirely in Camera map. An existing site keeps its connections. A new search can use the published graph and a previous investigation retains its earlier revision.

### EDIT-009 | Optional camera map generation and ongoing updates

For continuous indexing, keep the manual editor and add **Generate camera map** and a separate **Update map as new footage arrives** switch. Operators who know the site can use a fully manual map. Generating once should not automatically enable future updates.

**What exists today.** Continuous indexing prepares tracking results, selected images, appearance vectors and semantic vectors for registered recordings. Search currently compares a limited set of returned tracks within an investigation. There is no complete, permanent set of confirmed relationships between all cameras. Generating a site graph requires new analysis across indexed camera intervals.

#### Before generation

1. Let the operator select cameras and a date range and see how much footage is registered, indexed, missing or still pending. Explain what would need additional processing.
2. Show estimated additional storage, existing reusable data, temporary space, remaining budget and disk space where measurable, expected processing time and the impact on interactive searches. Mark uncertain estimates and explain why. Offer a smaller scope if capacity is limited.
3. Explain what will be saved, whether the result will be a new draft or an update to an existing map, and how manual edits will be protected. Provide **Generate** and **Cancel**. Start work only after confirmation.
4. Show progress by camera and interval, errors, partial coverage and controls to pause, resume or cancel. Keep the published map available throughout.

#### How to infer connections

Use compatible person appearance descriptors to find possible matches across cameras and compare the observed times. Look for repeated transitions across separate tracks and periods, likely direction, travel-time ranges and simultaneous visibility. Several images of one track count as one observation for this purpose. Clothing text similarity alone cannot establish a route.

Generate a graph containing the selected cameras, including isolated ones. Show supporting examples, observation count, date range, clock quality, uncertainty and contradictory evidence for each proposed link. Mark weak or unknown links clearly. Similar uniforms, crowds, incorrect clocks and gaps can produce false associations. A repeated A-to-C observation could also hide an unseen intermediate camera. The graph can suggest connectivity. Exact physical placement still needs operator input or separate calibration.

**Recommended safeguards.** Use time-bounded candidate comparisons and aggregate link statistics with representative evidence. Avoid storing every possible vector pair. Keep automatic evidence independent of the graph being evaluated so existing links do not reinforce themselves. Version the model, input period and generation settings. Recompute affected evidence when files, clocks or models change.

#### Operator review and automatic updates

- Show suggested additions, revisions and conflicts on the same editable canvas. Let the operator inspect supporting clips, accept, reject, correct or protect individual links and publish the selected changes.
- When ongoing updates are enabled, discover and register finalized footage using EDIT-003, finish indexing, and update the evidence and suggested graph incrementally. Show last update, pending changes and any missing coverage. Avoid counting a repeated import twice.
- **Recommended default** is to update the draft automatically and require review before replacing the published graph. Preserve manually protected links, rejected suggestions and node positions. Disabling updates stops future automatic changes while retaining the saved map.
- If indexing is incomplete, present the available subset honestly. An empty graph may mean too little evidence. Never invent edges to make the graph look complete.

**Completion check.** Generate a draft from a known set of indexed recordings, inspect the estimate and evidence, reject a misleading link and protect a manual one. Add new footage and confirm that only enabled updates change the draft. Test loss of clock alignment, repeated files, paused indexing and insufficient storage. Compare proposed links with independently verified routes and record false links, missed links, time and storage used.

### EDIT-010 | Explain storage and cache settings in plain language

Redesign Storage around the operator's main questions. How much space is used? What is taking it? How long will it stay? What will happen if I clean it up?

| Screen element | Information to show |
|---|---|
| Summary | Space used, remaining cache budget, actual available disk space if known, and expected time to reach the budget when enough history exists. |
| Breakdown | Search vectors, saved person images and any additional graph or journey evidence. Explain which data is counted in the budget, which is outside it and where original video lives. |
| Settings | Simple units, editable values and a short explanation beside each field. Keep exact technical values available in details. |
| Cleanup preview | Estimated space recoverable, protected work, evidence that may disappear and what a later search would need to rebuild. Distinguish saving settings from running cleanup. |
| Activity | Last cleanup, space recovered, pending removals, errors and what to do when usage remains above budget. |

**Suggested wording for the current policy**

- **Space for search data** — “Choose how much space PersonReId should aim to use for saved analysis. Recent or active work can temporarily keep usage above this amount.”
- **Keep unused search vectors** — “When space runs low, older search data can be removed after this many idle days. Searching that footage again may take longer.”
- **Keep person images and analysis** — “After this many idle days, saved images and related analysis can expire even when space is available. Older results may lose their images.”
- **Clean up now** — “Uses your saved settings. Original camera recordings stay in their archive. Rebuilding expired analysis requires access to those recordings.”

**Completion check.** An operator can identify what consumes space, distinguish the cache target from disk capacity, understand the effect on past investigations and see why cleanup may reclaim little space. Show a useful explanation when forecasts or disk measurements are unavailable.

### EDIT-011 | Lock a person, review the journey and export the map

Add **Lock person** to each V2 search result. Use the selected sighting as the reference for a deeper investigation. The current possible journey links only group the returned search cards. The requested journey needs to search the selected time interval beyond those initial results.

1. **Choose the reference.** Show the selected crop, camera, location and time in a persistent lock panel. Let the operator inspect the source clip, unlock or change the selection. Retain the selection while opening footage and the map.
2. **Choose the investigation window.** Start with the current search interval. Allow the operator to set a different start, end and camera scope. Offer all site cameras for a complete review, even if the initial search covered one location. Show any expanded scope, gaps and additional processing cost before starting.
3. **Find further sightings.** Use the selected track's appearance evidence to retrieve compatible tracks throughout the approved scope. Use compatible precomputed features and show unavailable intervals as gaps. Use the published topology and reliable timing to help rank possible links. Keep uncertain alternatives available for review. If the selected crop lacks usable appearance evidence, explain how to choose another reference.
4. **Show the person map.** Highlight cameras and locations on the site layout. Number visits in time order, including returns to earlier cameras. Show first and last sightings, camera names, times, duration where supported and a linked timeline. Selecting a visit opens the corresponding video. Step through visits or play the sequence.
5. **Explain uncertainty.** Use distinct markers and text for observed sightings, possible matches, inferred movement and missing footage. Show simultaneous views without inventing a travel order. A line between cameras cannot establish the exact path through a blind spot. Report the time and cameras actually searched, unfinished work and unavailable intervals.
6. **Review and correct.** Recommended controls include accepting or rejecting a suggested visit, viewing alternatives and refreshing the journey after a correction. Keep the original reference visible. A lock expresses the operator's selection and does not prove every match.
7. **Export map.** Provide **Export journey map** with a preview. Recommended initial formats are PNG for the map and PDF for a printable map with a chronological visit list. Include the selected window, time zone, camera and location labels, visit numbers, timestamps, legend, gaps, review status and map revision. Offer optional CSV or JSON for detailed sightings. Ensure the export reflects the reviewed journey and labels partial results.

**Example.** A jacket search at Gate returns a likely match at 09:03. The operator locks that sighting and requests 09:00–09:30 across the site. The map shows Gate at 09:03, a possible Lobby sighting at 09:05 and Gate again at 09:21. A corridor recording is unavailable. The operator can inspect both later clips, remove a false match and export the reviewed map with the corridor gap still visible.

**Implementation impact.** Adapt the useful interactions in the legacy person lock, visit timeline, person map and journey export components to site IDs, absolute times and V2 recording revisions. Add a reference-based archive query and a journey record that ties the reference, scope, reviewed sightings, model and topology versions together. Define retention and expiry behaviour alongside EDIT-010. Show when a saved sighting outlives its clip or crop.

**Completion check.** Lock a result, find a valid additional sighting outside the initial result limit, handle a repeated visit and missing interval, inspect and correct a match, export the map and unlock. Repeat with complete and partial indexed coverage. Verify zero video jobs from journey expansion. A single sighting should still yield an honest one-stop map.

## Operator experience after R7e

An operator should be able to connect recordings, see what is searchable, leave to do other work and return exactly where they stopped. A camera map is optional. The examples below describe the requested experience. Specific labels, visual treatments and safeguards are proposed defaults.

### Walkthrough findings

Reviewed the running eight-camera Sequence 1 site in Edge on 27 December 2026. Visited all seven navigation tabs, opened the three map panels and reopened a saved red-shirt investigation. Checked page width at 390 px on the journey, Setup, Storage and Camera map. None overflowed the page horizontally in those states. This was a navigation review. No archive changes, deletions, new reviews, schedule changes or publications were made.

| Where | What an operator encounters today | Consequence |
|---|---|---|
| Search → History → Search | Typed a jacket query, left and returned. The text box was empty. History lists submitted searches. | An unfinished thought disappears even on a short detour. This is the highest priority defect. |
| Cameras and Coverage | Playback offers 1, 4 or 8 cameras per page. Coverage lists registered intervals and asks the user to open a camera for processing details. | Seeing a playable clip can lead someone to expect a search result immediately. Show readiness alongside availability. |
| Setup | Archive root, a filename format example using percent codes, registration counts, worker checks, map and storage links, schedule type, dates and camera checkboxes share the workflow. | A first-time user can finish registration and reasonably believe the recordings are searchable. Automatic registration and scheduled processing are separate controls today. |
| Background indexing | Existing schedule cards report jobs and segments, with controls on individual schedules. | Someone with eight registered cameras still needs to work out which footage is ready and whether a pause affects future recordings. |
| Camera map | Three expandable tools sit above the editor. An empty site says “Published revision 0” and “No map published yet.” The history panel offers to discard the draft. | The user cannot easily tell which map is saved, safe to edit or affecting a search. |
| Storage | The site showed 63.12 MiB of managed data, a 10 GiB budget, 11.4 GiB free on the evidence volume, 98.3 MiB in a shared database and 13.89 GiB of catalogued video. | These figures have different scopes and some overlap. Adding them gives a misleading total. |
| Search results and saved journey | Numeric group IDs and similarity scores appear early. The reopened review listed eight coverage rows, 734 compared tracks and 120 ranked candidates, with a two-entry reviewed timeline. | Finding the confirmed sequence and checking the next possible sighting requires reading a lot of processing detail. |

### EDIT-012 | Keep work when switching tabs · highest priority

Treat each main navigation item as a workspace within the current site. Returning by sidebar, internal shortcut or browser Back/Forward should restore the last task, including scroll, selected item, open detail, keyboard focus and unsaved fields. Preserve existing History and Coverage workflows.

| Workspace | Keep on return |
|---|---|
| Cameras and Coverage | Day, shared playhead, playback state, preview quality, page, selected camera, zoom and expanded intervals. Suspend hidden playback and resume from the saved position without loading 22 hidden streams. |
| Setup and indexing | Connection step, scan reference, unresolved mappings, name and location edits, selected cameras, filters and expanded progress. |
| Search and History | Prompt, date, time, locations, selected cameras, proposed scope, follow-up, request, results position, review filters and the history entry being read. |
| Locked person | Reference, time scope, current sighting, playback position, map view, decisions and unsaved review. |
| Camera map | Unpublished nodes and connections, partial form, selection, zoom, pan, undo/redo and open suggestions or version comparison. |
| Storage | Current section, unsaved limits, units and cleanup selection. Recalculate any impact estimate before confirmation. |

- Restore local edits and refresh changing server facts separately. A scan or index continues while away. Reattach to the existing operation without submitting it twice. Flag stale plans or conflicting changes and offer to review them while keeping the draft.
- Show **Unsaved changes**, **Saved** or **Could not save** accurately. Provide explicit reset and discard actions. Returning to a tab must never confirm deletion, publication or another consequential action.
- Isolate work by user and site. Warn before abandoning unsaved work on site change, clear sensitive state on sign-out and avoid storing imagery in browser drafts. The guarantee covers tab changes within the app. Recovery after closing the browser is a separate decision.

**Check** — Start a search, set a time, edit a map connection, check indexing and return to both tasks. Repeat with a locked sighting and an unfinished location edit. Nothing resets, no extra jobs appear and progress is current.

### EDIT-013 | Connect an archive once and recognize the cameras

Make **Connect recordings** the only primary task on an empty Setup page. On a connected site, lead with the folder, last successful scan, camera count, searchable coverage and **Manage cameras**. Keep indexing visible here. Leave graph editing in Camera map and detailed retention settings in Storage.

1. **Choose folder.** Offer a picker for permitted folders on the machine running PersonReId and a paste-path fallback. Show a sample folder tree and explain that the originals stay there. Distinguish a server folder, a mounted share and a recorder web login. If only a viewing website is available, explain how to request a readable recording share or standard export from the installer.
2. **Check folder.** Verify read access for scanning and processing. Detect camera folders or channel identifiers, date folders and filename times. Show sample stills, local times and the detected time zone. Hide manual time patterns and diagnostics under **Fix detection**. Provide a useful next action for inaccessible paths, unsupported files, incorrect dates and empty folders.
3. **Connect and start.** Explain before connection that eligible recordings will be prepared automatically, consuming disk and processing time. Show any available size estimate. Once connected, scan and start eligible work without requiring another schedule, date entry or map. Show discovered, ready to watch, preparing, searchable and needs review separately.
4. **Review exceptions.** Show the original folder/channel, sample video, proposed camera and first/last times side by side. Let the operator choose an existing camera or create one. Never silently combine identical channel names from different recorders. Hold ambiguous files for review while verified cameras proceed. Reuse confirmed source and channel mappings on rescan. Renaming a camera or changing a location must preserve its identity and history.
5. **Keep up to date.** Discover finalized additions automatically, skip duplicates and files still being written, flag replacements and report a disconnected source without erasing its catalogue. Offer **Scan again** and **Test connection**. Preserve existing installations, mappings and intentional pauses when reconnecting or upgrading.

**Camera selection** — Use searchable rows with a thumbnail, editable friendly name, original channel, location, time span, indexing switch and status. Selecting a row opens a preview and location editor without toggling processing. Offer **Assign location**, **Create location**, **Change** and **Remove assignment**, including bulk assignment with a count and preview. Allow multiple cameras per location. Unassigned cameras can still be searched. Sync edits with Cameras, location filters and the map. Keep advanced source details collapsed.

**Check** — Connect an archive with two valid channels and one ambiguous channel. The first two start automatically. Resolve the third, assign a new location, rescan and verify that neither cameras nor work are duplicated.

### EDIT-014 | Automatic indexing with clear progress and control

Background indexing is on by default at installation. Prepare all eligible existing recordings from the earliest available footage and follow new recordings as they arrive. No required schedule wizard. Keep custom ranges and diagnostics available for advanced use. Search continues to read only prepared intervals. Show partial coverage before running a search and offer **View progress** without losing the query.

**Proposed panel** — A single summary card with a large percentage, labelled progress bar, searchable duration, last update and **Pause all**. Below it, show compact camera rows with miniature coverage bars, current time interval and independent switches. Use short labels, icons and text alongside colour, modest animation when progress changes and reduced-motion support. Keep controls keyboard accessible. Collapse technical job counts under **Details**.

> **Preparing recordings · 60% searchable**
>
> 3 h of 5 h ready across 8 cameras · 5 preparing · 2 caught up · 1 paused
>
> You can search the ready portions now.
>
> **View cameras** · **Pause all**

- Count unique searchable recording seconds per camera divided by eligible recorded seconds in the displayed scope. Count overlapping clips once per camera and simultaneous cameras separately. Require all search features for a ready interval. Exclude actual recording gaps and report them separately. Show paused and failed coverage explicitly so pausing cannot make an incomplete archive look complete.
- While discovering files, show counts and **Scanning** until the total is known. Distinguish the initial archive from new arrivals. Once caught up, show **Up to date through [time]** and the latest backlog. Show an ETA only when measured throughput supports it. Show current activity and last progress even during a long first job.
- Distinguish **Waiting in line**, **Preparing**, **Paused by you**, **Paused for low space**, **Processor offline**, **Folder unavailable**, **Needs attention** and **Up to date**. Offer the relevant recovery action. A disconnected processor should never look like an indefinitely animated 0%.

| Control | Expected effect |
|---|---|
| Pause all / Resume | Stop new processing across the site, including new arrivals. Show any work finishing safely. Preserve each camera's preference, existing searchable data and the global pause across restarts. Resume only enabled cameras. |
| Camera on / off | Off pauses indexing for this camera and keeps existing results, registration and playback. It does not switch off the physical camera. On catches up missing intervals when the global pause clears. |
| Select cameras | Enable or pause selected cameras across pages. Clearly distinguish **Select this page**, **Select all matching** and **All cameras**. Preview the count and affected names. |
| Clear index | Pause affected cameras and remove the selected derived search data only after confirmation. Keep them paused until the operator chooses to restart. |
| Clear and rebuild | After confirmation, clear the selected cameras' index and restart at the earliest available recording. Honour global pause and resource limits. Show new progress and missing source intervals. |

**Reset safeguards** — Show cameras, dates, affected searches and evidence, expected space reclaimed and approximate rebuild cost. Check source availability first. Protect other cameras, shared data, saved decisions, map versions and original recordings. Explain any evidence that will become unavailable. Drain in-flight writes, prevent obsolete results from reappearing and distinguish a reset from ordinary retention cleanup so expired data is not continually rebuilt.

**Check** — Pause one camera, pause all, add footage, restart the service and resume all. The first camera stays paused. Rebuild just that camera and confirm the others stay searchable and original files are unchanged.

### EDIT-015 | Save the map and choose whether search uses it

Keep **Save map** visible beside the map title. Explain three separate actions in everyday language.

| Action | What changes |
|---|---|
| Save map | Persist a private working draft for the site operator to reopen. Show the last saved time, unsaved changes and retry on failure. Saving alone never changes search. |
| Publish version | Review what changed and create a stable version. Keep the previous version available. Publication alone never enables map-assisted search. |
| Use this map for search | Explicitly select a published version and enable its use. Show **Search uses version 3** or **Map off for search** in Camera map and proposed searches. Offer a clear off switch. |

**Proposed default** — Off until explicitly enabled. With no publication, explain **Publish a map to use it in search**. Keep the active version pinned until explicitly replaced. Show existing sites which behaviour is being changed before migration. Never silently enable a draft, restored version or generated suggestion.

- With the switch off, ignore graph connections in planning, camera expansion, filtering, ranking, grouping and new locked-person comparisons. Explicit camera, location and time filters still work. A visual map can show observed sightings without inferring a route. Explain when a prompt needs a map and offer a simpler search.
- With it on, identify the exact version and explain how it influenced results. If unavailable, disclose the issue and offer to continue without it. Record the choice with each investigation so later changes do not rewrite history. Recheck the plan when the setting changes before submission.

**Check** — Save, leave and reopen a draft. Publish and run the same query with the switch off and on. Verify the recorded version and actual use of graph relationships, even if the top match stays the same. Turn it off and reopen the original investigation.

### EDIT-016 | Make map suggestions and version history approachable

- **Generate camera map** means **Suggest connections once**. Explain that it uses already searchable recordings. Offer a suitable time window, camera previews, coverage, estimated time and extra space. Explain missing evidence and how to proceed when fewer than two cameras are ready. Show progress, cancellation, partial results and a useful empty state.
- **Automatic map suggestions** means **Keep suggesting as footage becomes ready**. Give it an independent switch, plain-language time range, camera scope, last check, pending changes and pause option. One-time generation never turns it on. Turning it off retains reviewed work.
- **Review suggestions** in a side panel beside the map. Highlight the selected arrow, names, direction, travel time, example clips and uncertainty. Allow accept into draft, edit, reject or protect a manual link. Group duplicates and conflicts. Never automatically publish or change the version used for search.
- **Published revisions** becomes **Version history** with date, author when available, change summary, small preview, comparison and distinct **Latest** and **Used for search** badges. Restore into a draft with a warning about unsaved edits. Show **No published map** instead of revision zero. Separate destructive actions from ordinary navigation.
- Preserve visible arrows, trackpad zoom, undo and redo. Add fit-to-view, find camera, focus neighbours and a list alternative. Keep advanced relationship details out of the initial editing path.

**Check** — A first-time operator can distinguish a suggestion, saved draft, published version and active search map, then restore an older layout without affecting live searches.

### EDIT-017 | Explain archive storage at a glance

Lead with **Enough space to continue?**, **How much footage is searchable?** and **What can I safely remove?** Show the most urgent condition and one relevant action first.

| Section | Plain-language content |
|---|---|
| Original videos | Where recordings live, catalogued size, accessibility and who manages deletion. Explain that clearing search data leaves recordings alone. |
| Search data | Show used versus allowed space with a labelled bar. Explain vectors as search data and cached previews as small images. Link to usage by camera and date. |
| Server space | Show actual free space, protected reserve and whether indexing can continue. Distinguish a site limit from a shared disk. Keep database, volume and technical units under Details. |
| Saved investigations | Explain what stays saved, when reviews expire and why linked clips or previews might disappear sooner. |
| Manage space | Offer readable GB and days, explain the cache policy with an example, preview affected dates and cameras, confirm changes and show the outcome. Link to pause or rebuild controls. |

Show forecasts only with enough usage history. Explain what happens if the limit is reached, when work resumes and what requires intervention. Never add overlapping storage counters. Distinguish ordinary cleanup, clearing an index and rebuilding it.

**Check** — With a low-space warning, an operator can identify the constrained disk or budget, preview the effect of cleanup, cancel safely and return to indexing without losing work.

### EDIT-018 | Put the locked person's journey first

After **Lock person**, keep the reference image, camera, location, time and **Change person / Unlock** visible. Explain that the lock selects a reference for comparison. It does not verify identity.

1. Open a focused journey workspace with the map fitted to the sightings and a linked chronological timeline. Default to the reviewed route, with a separate **Possible sightings** layer and count. Collapse raw scores, group IDs, coverage rows and processing diagnostics.
2. Number visits by time, including repeated visits to the same camera. Use visible arrows, timestamps and location labels. Distinguish the reference, accepted observations, unreviewed candidates, uncertain gaps and rejected items by symbols and text. Avoid drawing an unobserved path as fact.
3. Selecting a marker or timeline row highlights both and opens the matching clip beside the reference. Provide previous/next, zoom, fit route, filters, accept, reject and undo. Keep the selected visit in view after review. On small screens switch between Map, Timeline and Footage without resetting the selection.
4. Keep **Save journey**, **Export journey map** and **Back to results** easy to find. Preview a readable PNG/PDF with legend, time zone, scope, gaps and review status. Exclude unreviewed matches by default. Keep the site editor separate from this person's route.
5. Handle a single sighting, missing location, no published map, map disabled for search, missing clip and partially indexed range. Always offer a chronological list. Mark unavailable evidence and offer to adjust the scope without unlocking.

**Check** — Lock a result, inspect two cameras, accept one candidate, visit Storage and return, reopen the clip, undo a decision and export the reviewed route. Verify the map, list and export agree.

### EDIT-019 | Make 22 Sequence 2 cameras practical

**Assessment** — The known [Sequence 2 roster](scout_dataset_split.md) contains 22 expected channels (0, 2 and 5–24). Preserve these IDs. Cameras 1, 3 and 4 lack local timing and annotation coverage. Verify the files before treating that as the final inventory. Both [generation](../../app/api/topology_generation.py) and [automatic updates](../../app/api/topology_updates.py) accept up to 24 cameras. This verifies the input count only.

| Question | Current evidence and implication |
|---|---|
| Can all 22 be connected together? | Target one connection and a complete inventory. Queue work within server capacity. Enabling 22 cameras must not require 22 simultaneous AI workers. Show waiting cameras and keep search responsive. |
| Can I watch them together? | Current playback offers up to eight per page. Expect 8 + 8 + 6, keeping one clock across pages. Distinguish all-camera search from live decoding of 22 previews. A simultaneous 22-stream wall has not been verified. |
| How long to prepare them? | Assuming 11,960 frames each at 10 fps, 22 × 1,196 seconds is about 7.31 camera-hours. At the [R7c measured rate](../../archive/project-history/architecture/scout_indexing_capacity.md) of 0.749 new camera-hours per elapsed hour, allow roughly **9.8 hours** as a first estimate. The sample had only 30 fresh camera-minutes in a mixed-cache run. Scene density, hardware and segment boundaries matter. This CPU rate cannot keep up with 22 continuously recording feeds. |
| How much space? | At 38.81 MiB per new camera-hour, roughly **284 MiB** for vectors and JPEG payload alone. Add source MP4 storage, database overhead, indexes, temporary space and headroom. Check real disk space before starting. |
| How fast is search? | The [R7e rehearsal](../../archive/project-history/architecture/scout_showcase_rehearsal.md) reports 4.699 seconds at the 95th percentile over 30 warm searches on eight cameras and two minutes. This does not predict full 22-camera latency. Show coverage and never trigger hidden indexing on search. |
| Can I trust timing? | The local camera 0 and 2 comparison found 9 of 1,200 shared frames over 250 ms apart, peaking at 451 ms. Flag uncertain alignment before using short transitions as evidence. |

**Full-site acceptance scenario, pending footage** — Connect all verified channels, compare each preview and timestamp to its source, assign locations in bulk, select cameras across pages and check synchronized playback while processing. Pause selected cameras, disconnect and reconnect a source, and verify restart recovery. Measure CPU, memory, disk peaks, backlog, failed intervals, time to first searchable footage and completion. Compare indexed search latency during and after processing. Review suggestions across up to 231 unordered camera pairs, inspect a crowded route and export it. Check that no camera silently disappears from selection, progress, results or the map. Record actual measurements before claiming full-site readiness.

## First-time use and image search

**28 December 2026 · [Dedicated R9 implementation plan](../../archive/project-history/architecture/operator_ui_revision_plan.md).** A first-time operator should be able to tell what is happening, what to do next and whether an action will change anything. The **Request** lines capture the owner's feedback. Layouts, defaults and additional improvements below are recommendations for review. These entries do not mark implementation or R8h acceptance complete.

**Review evidence.** Compared the supplied Setup screenshots with the running eight-camera Sequence 1 site in Edge at 1366 × 768 and 390 × 844. Visited all seven V2 tabs, expanded a coverage interval and the three map tools, opened the date picker, followed History into a saved journey and checked a site without a connected archive. Reviewed the corresponding components and search endpoints. This walkthrough did not change the archive, submit a search, edit a map or run cleanup. A first-time operator still needs to try the revised flows.

### EDIT-020 | Search by image, description or both

**Request.** Add **Share image** beside the prompt in Search. An operator with a photo and dates can search with the text box empty. An operator with a description can search without a photo. They can also use both in the same search.

| What the operator provides | Expected behaviour |
|---|---|
| Image and selected day or time range | Review the selected person and search by appearance. Never request a description. |
| Description with dates in the prompt or picker | Keep the existing English text flow. Never request an image. |
| Image and “near the lobby yesterday morning” | Use the image for appearance and the text for place and time. Clarify any ambiguous scope. |
| Image and “wearing a red jacket” with a time range | Use both visual and clothing evidence. Show both inputs in the review. |
| Image or description without a usable time | Ask for the missing date or time inline. Retain the image, crop, text and location. |
| Only dates or an empty person search | Say “Add a photo or describe the person.” Preserve existing coverage questions. |

**Suggested interaction**

1. Keep one form with **Share image**, **Set date and time**, **Set location** and **Plan this search**. Offer **Choose file**, paste and drop. Say “Used only on this PersonReId server.” Show a thumbnail with **Change**, **Crop** and **Remove**. Start with one reference photo per search. Multi-photo matching is a separate decision.
2. For a group photo, ask “Which person?” and let the operator select a person or crop manually. If detection fails, offer cropping or another photo. Explain unsupported, damaged or oversized files next to the image. Preserve the remaining form on failure or cancellation.
3. Show one compact proposal with the reference, description, resolved dates in site time, cameras, map status and searchable coverage. Offer a full local day when only a date is chosen and show its bounds. Resolve conflicting dates or locations before submission. Changing any input invalidates the old proposal.
4. Search only after confirmation. Show **Possible matches** with the camera, time, clip and **Lock person**. Only an actual archive sighting can start a journey. An uploaded image supplies no verified camera or observation time. Never infer a route from the photo alone.

**Why this requires backend work.** The [V2 form](../../web/search-plan.tsx) and [planner](../../app/api/search_plans.py) require text. [Archive retrieval](../../app/api/archive_search.py) expects an original prompt and ranks semantic matches. The [old image picker](../../web/image-query.tsx) and [image API](../../app/api/images.py) target V1 runs. Reuse suitable selection and validation behaviour. V2 needs its own site-scoped image input, planning, retrieval, follow-up and History handling without filler prompts.

- Encode the selected crop locally with the appearance model and preprocessing used by the indexed tracks. Compare compatible appearance vectors within the reviewed scope. For mixed queries, combine the appearance and descriptive rankings explicitly. Keep time and location as filters. Test that changing either input can affect the result. If a model is unavailable or incompatible, explain which input cannot be used and ask before continuing with fewer inputs.
- Keep the indexed-only rule. Encoding the query photo must never start video indexing. Distinguish **No searchable footage**, **Partial coverage** and **No matches**. Respect the selected map revision and existing site boundaries.
- Keep the photo in memory across in-app tab changes. Validate file type, size and decoded dimensions on the server. Limit temporary references to the current site and session, expire abandoned queries and clear replaced or removed images. Keep photo bytes out of URLs, logs, persistent browser drafts and History. Save the search type, scope and result references under existing retention rules. Reopening saved results should work without the original photo while evidence remains available. Ask for the image again to rerun an expired query.

**Check** — Exercise every row above, a group photo, an invalid file, an expired reference, a tab detour, a site switch and a model mismatch. Verify no new archive jobs. Reopen an image-only result from History, play the clip, lock a sighting and review the journey. Repeat a text-only search as a regression check.

### EDIT-021 | Give Setup one clear starting point

**Request.** Redesign everything above **Background indexing**. Remove **Site settings** and both shortcut lists entirely. Do not replace them with another checklist or move them into a dropdown.

| Remove from Setup | Current entries |
|---|---|
| [Archive setup steps](../../web/registry.tsx) | Connect recordings, Manage cameras, Check camera playback, Prepare footage for search, Review storage |
| [Finish setup](../../web/archive-setup.tsx) | Prepare footage for search, Review storage and retention, Check playback in Cameras |

**Observed.** All eight links inherited the pale sidebar colour from [archive.css](../../web/archive.css) on a light surface. On the connected site the folder heading began around 606 px down the desktop page and Background indexing around 1,433 px. On mobile indexing began around 1,576 px. A returning user sees connection instructions even when the folder is already connected.

**Suggested layout**

| State | Show first | Reveal only when needed |
|---|---|---|
| No folder | **Connect an archive folder** and **Choose folder**. “Your recordings stay where they are.” | Browse permitted server folders, with **Paste path** as an alternative. Explain a missing mount or web-only recorder when relevant. |
| Folder selected | Folder name, **Scan folder** and **Change**. Show scan progress in place. | Full path, filename rules and time corrections. |
| Scan completed | “8 cameras found · 1 needs review.” Preview exceptions first. **Connect and start indexing** with a short disk and processing notice. | Per-camera preview, mapping, location and time correction. Keep ambiguous files out until resolved. |
| Connected | A compact folder row with status, camera count, last scan and **Add folder**. Put **Background indexing** immediately below. | Folder details, rescan, automatic discovery, registration history and access checks. Surface active failures with a recovery action. |
| Folder unavailable | Name the affected folder, last successful scan and **Retry**. | Diagnostic details. Preserve mappings, indexed work and intentional pauses. |

Keep the existing site selector in the header. Move site creation and **Edit site** out of routine Setup into first-run or administration, preserving a way to create the first site and confirm its time zone. Keep camera naming, location assignment, bulk editing and indexing switches available together under **Cameras**. Retain playback in Cameras and space controls in Storage. Limit sidebar styles to the sidebar.

**Check** — On a fresh installation a person can connect a folder without knowing server terminology. On a healthy connected eight-camera site, the indexing summary is visible without scrolling at both review sizes. Verify the removed links and settings are absent, the folder wizard stays closed on return, and one ambiguous channel does not block verified cameras. Rescanning preserves camera identities and pauses.

### EDIT-022 | Keep the camera map visible while using its tools

**Request.** Replace the long **Suggest once**, **Keep suggesting** and **Version history** dropdowns with simple controls. Opening any of them currently adds a form or history above the editor.

**Suggested design.** Put three labelled controls beside the map toolbar. Open one side panel at a time on desktop and a dismissible sheet on mobile. Keep the current zoom, selection and unsaved draft when closing. Use one sentence of help and one primary action per step.

| Control | First view | Next action |
|---|---|---|
| **Suggest once** | Selected cameras, dates and searchable coverage | **Check coverage** → review cost and clock checks → **Find connections**. Show progress, cancellation and candidate arrows. |
| **Keep suggesting** | On/off state, last check and pending count | **Configure** or **Pause**. Show camera scope, time window and clock checks when configuring. Keep previous decisions. |
| **Version history** | Dated changes with **Latest** and **Used for search** badges | **Compare** or **Restore to draft**. Warn about unsaved edits. Hide unavailable actions when no versions exist. |

**Check** — A user can run a one-time check without enabling recurring checks, inspect a suggested arrow and return to the same map position. Accepting a suggestion or restoring a version changes only the draft. Keep **Save map**, publish and **Use this map for search** independent. Verify with no published map and with an older version active for search.

### EDIT-023 | Make Storage readable at a glance

**Request.** Keep the existing Storage functionality and simplify its presentation. The current screen shows four technical breakdowns, retention fields, cleanup and camera index controls together.

**Suggested first view** — Answer “Can indexing continue?” first. Show one labelled search-data usage bar, server space available above the reserve and one relevant action if space is low. Say “Your original videos stay in the archive.” Keep the site limit and shared disk separate. Never add their free-space figures together.

- **Space details** opens the breakdown of previews, search features, saved journeys, maps, original recordings, database usage and any reliable forecast.
- **How long to keep data** opens readable size and day settings with an example of which footage would expire. Preserve the distinction between recording age and time since last use.
- **Free up space** previews affected cameras, dates, estimated savings and lost search coverage. Keep **Clear camera index** and **Rebuild** separate. Show the consequence for linked evidence before confirmation and allow cancellation.

**Check** — Test healthy, low site budget, low server disk and unavailable readings. An operator can name the limiting factor, tell whether original video is safe, preview cleanup and cancel without changing anything. Unknown capacity must never display as healthy.

### EDIT-024 | Make every tab understandable on first use

**Request.** Apply the first-look principle across the application. The following findings and suggested refinements are proposals for the next review. Preserve the existing Coverage and History workflows from EDIT-006.

| Area | Finding | Recommended refinement |
|---|---|---|
| Navigation | The header refresh can discard work and “Open camera registry” points to Setup. | Use the visible tab names everywhere. Refresh current data in place when possible. Keep unsaved work, focus and scroll position across tab changes. |
| Cameras | The wall shows a shared clock, page size and playback controls. “8 of 8 cameras with footage” describes availability only. | Keep the clock and playback controls together. Label **Can play** and **Ready to search** separately. Show the visible range and total across pages. |
| Coverage | A short clip is hard to see on a 24-hour bar. Expanded rows list tracking, semantic and appearance stages. | Show exact playable and searchable times with a labelled gap key. Put technical stages under **Details**. Offer **Search this interval** with the camera and time prefilled for review. |
| Search and results | The form repeats indexed-only guidance. Match cards expose cosine scores, detection confidence and group IDs. | Give one readiness message. Lead with the image, place, time and clip. Put scores under **Why this result?** and explain uncertainty. |
| History | Repeated prompts look alike. Job counts compete with the date and outcome. | Label **Image**, **Text** or **Image + text**. Show time range, status and **Open saved journey** when available. Keep job counts under details. |
| Locked journey | The saved view offers Back, Change and Unlock together, plus three sighting lists. | Keep the reference and selected visit visible. Prioritize **Review next** and **Save**. Show what will be exported, including gaps and unsaved changes. Preserve timeline, clip and map selection on mobile. |
| Camera map | Several editing controls precede the diagram. A new user must infer the difference between saved and active. | Keep the diagram in view with a persistent **Search map off** or **Using version …** label. Show a single first action on an empty map. |
| Setup and indexing | Some partially indexed cameras show **On** and **No Active Schedule** together. Registration counts have literal question marks between them. | Separate permission to index from actual progress. Show **Preparing**, **Waiting**, **Paused**, **Up to date** or **Needs attention** with a reason and a useful next action. Fix separators and singular/plural labels. |
| Storage | A healthy site still exposes detailed settings and destructive controls. | Show the limiting resource first and open only the relevant action from EDIT-023. |

**Cross-page checks for the next plan**

- At desktop and phone widths, verify readable contrast, visible keyboard focus, labelled icons, touch targets and status text that works without colour. Test loading, empty, partial, disconnected and retry states. Keep warnings visible when technical details are closed.
- With the local eight cameras and a separately labelled 22-channel UI fixture, verify page selection, hidden cameras, long names, unassigned locations, late starts and tab detours. Simulated channels cannot establish real throughput or playback timing.
- Ask a first-time operator to connect a test folder, identify searchable footage, pause one camera, run each search mode, reopen a journey, find the active map and preview cleanup without coaching. Record hesitation, wrong turns and requests for help. Fix and repeat affected tasks before claiming first-use success.

### EDIT-025 | Recover from a photo search worker timeout

During the R9g owner review, automatic detection timed out and the operator selected the person using a manual crop. The combined search planned successfully over 12:43:03–12:48:00 Asia/Kolkata. Both detection and result retrieval returned HTTP 503. The API logs showed polling from the older text worker without the photo detection and appearance encoding capabilities required by the archive workflow.

The preview now runs the archive search worker on API port 8004. If a worker does not claim an archive query within five seconds, the app explains the worker issue. **Retry detection** reuses the selected photo, and manual crop remains available. **Retry review** retries the query while the selected photo remains valid. If the API has restarted, attach the photo again. Use [Start Archive Search.cmd](../../Start%20Archive%20Search.cmd) to start the preview worker.

A browser check used a local SCOUT Camera 0 frame and the reported description and time window. Retrying detection returned 11 boxes in 4.48 seconds. Selecting one box without manual cropping returned 20 possible matches in 3.92 seconds. The plan retained the existing coverage gaps. The original uploaded photo was unavailable for this verification.

### EDIT-026 | Make Coverage understandable at a glance

The earlier timeline used green for readable recordings, including footage that person search could not use. It also spread short recordings across the whole day and hid exact search availability inside each camera.

Show the recording date, site time zone and camera counts for playback, search readiness and footage awaiting indexing. Use a labelled legend for searchable, watch only, unavailable and no recording. Open on recorded hours and let the operator switch to the full day or check a specific minute. Keep camera, location and footage status filters together.

Show exact intervals and their available actions when a camera opens. Playback works where the selected time has a single readable recording. **Search this interval** opens a separate draft for the exact camera and time. Use Setup to investigate unavailable sources or monitor background indexing.

### EDIT-027 | Explain idle indexing and finish the preview backlog

The eight-camera preview showed 5,988 of 9,568 footage seconds searchable. Its previous schedules had ended, and the archive was registered before automatic enrolment was enabled for new sources. No camera or site pause, disk reserve breach or storage budget limit was present. The number beside the bar described footage left to index.

Reviewed and started a fixed schedule for the seven incomplete cameras from 12:40:04 to 13:00:00 Asia/Kolkata on 25 December 2026. Existing features are reused, and the schedule is bounded to recordings already in the preview. Setup now labels remaining footage and explains when the percentage updates. Use **Choose indexing range** when a camera has available footage outside a schedule.

The first new tracking step completed and the worker picked up the next segment. The browser showed **Indexing now** with a completed-step count. Searchable coverage remained at 62% at that check while the remaining feature steps ran.

Follow-up inspection found one native CPU indexing worker and no failed jobs. Camera 5 had 896 of 1,196 seconds searchable. Its final five-minute segment took 233 seconds for tracking and 219 seconds for appearance encoding. The worker then encoded 232 crops for text-to-image retrieval. The coverage percentage counts a segment only when tracking and both encoders finish.

The earlier [R7c CPU run](../../archive/project-history/architecture/scout_indexing_capacity.md) indexed 30 fresh camera-minutes in about 40 elapsed minutes. At that rate the original 59.7 camera-minute backlog would take about 80 minutes. The new stage timings vary, so use this as a reference measurement. Profile decoding and the two encoders on the same representative clips before changing sampling or model settings. Test cross-track appearance batching with descriptor and ranking comparisons.

## Operator review before M16

**Reviewed for R10 · 28 December 2026 · baseline 4983807.** Implementation and local acceptance are pending. These entries refine the earlier designs, including EDIT-006 for Coverage and History. Preserve existing data, indexed-only search, temporary photo handling, operator approval of map changes and reviewed-only exports.

The second Edge walkthrough used the eight-camera Sequence 1 preview at 1366 × 768 and checked navigation at 390 × 844. These are observations from a running development site. Counts change as indexing progresses. No new operator study, destructive cleanup, full-dataset benchmark or 25-stream playback test took place.

| Priority | Recommended order |
|---|---|
| First | Correct saved-review status (028), clarify coverage (029), simplify Search (030), support selecting a person in playback (031) and streamline journey review (032). |
| Next | Improve History (033), camera wall (034), map (035), indexing (036), navigation (037) and continuity (038). |
| Polish | Clarify storage and cleanup (039) and standardize language, dates and accessibility (040). Apply accessibility checks throughout. |

### EDIT-028 | Tell saved reviews apart from running searches

**Observed.** History showed a finished search. Seven seconds after opening its saved journey, the page still said **Finding Matches** above two reviewed visits and 28 possible sightings. History uses job counts in `web/archive.tsx`. In `web/search-plan.tsx` a completed or partial phase without result data falls back to “Finding matches”. That label alone cannot establish that work is running.

- Give saved journeys their own heading and saved time. Show a separate loading indicator only for data still being retrieved. Distinguish processing, complete, partial, no matches, expired evidence and unavailable review.
- Explain what remains accessible and offer the appropriate retry or reattachment. Opening a saved review must never silently submit another search.
- **Check** a fresh search, a partial result, a saved journey with delayed results, an expired photo and an offline worker. History and detail must agree about the outcome. A saved route stays readable when only its clips are missing.

### EDIT-029 | Count each camera once in Coverage

**Observed.** The second visit reported eight cameras that could search and five needing indexing. Three had full coverage and five had partial coverage. All eight could play. These counts describe different things.

- Separate playback availability from a breakdown of **Fully searchable**, **Partly searchable**, **Waiting for indexing**, **Recording unavailable** and **No recording**. For the selected time, classify readable recordings by the fraction searchable. With none readable, distinguish missing files from no recorded interval. Flag gaps and unreadable portions separately even when all readable footage is indexed.
- Make each count a filter, including a shortcut to all incomplete cameras. Show the active date, range and filters, with **Clear filters**. Explain whether unprepared footage is queued, paused or outside a schedule. Show an estimate only when supported by recent work.
- **Check** counts sum to the selected camera population. Preserve recorded-hours zoom, full-day view, exact intervals and playback. Camera 2's 12:45–12:50 interval on 25 Dec 2026 correctly prefilled camera and time in Search. Keep this working, including site time zone, without overwriting another draft.

### EDIT-030 | Make search scope and results easy to scan

- Lead with one description field, **Share image**, date/time, optional location and **Review search**. Keep photo-only, text-only and combined modes, automatic detection, person choice, retry and manual crop. Explain photo expiry and preserve valid inputs after errors.
- Offer available recording dates, a specific interval or **All searchable footage** within supported limits. Show the actual range and camera count before confirmation. Help users narrow oversized requests. Never start indexing from Search.
- Show one compact summary with local time, cameras, searchable fraction of requested camera-time, excluded intervals, **Change scope** and **Start search**. Ask only for missing information. Block empty coverage with a link to available times. Put conversation, parsed attributes, capabilities, map reasoning and technical coverage under details. Keep material exclusions visible.
- Lead results with image, place, time, playback and **Lock person**. Offer grid/list views. Move raw scores and group IDs under **Why this result?** Explain that similarity ranks candidates and cannot confirm identity.
- **Check** all three modes, missing dates, overnight ranges, partial and empty coverage, conflicting filters, invalid images and worker retry. Verify the submitted scope matches the preview and a double-click submits once.

### EDIT-031 | Search for a person directly from playback

- Add **Find this person** to paused archive playback. Freeze the exact frame, highlight detected people and allow selection or manual crop. Offer retry when detection is unavailable. Show the selected reference before leaving playback.
- Carry source camera, site and timestamp into a temporary search draft. Distinguish the source from the cameras to search. Offer other cameras and an editable time range. Reuse EDIT-020 expiry, removal and privacy rules. Avoid saving the frame to History or browser storage.
- **Check** a frame with multiple people, no detection, an unavailable frame and an expired selection. Cancel returns to the same paused frame. Confirming opens review without a screenshot, upload or automatic submission.

### EDIT-032 | Put the reviewed journey first

- Open a dedicated view with reference, reviewed count, map, chronological visits and clip playback. Collapse the unrelated new-search form. Synchronize selected stop, timeline, map and clip. Preserve selection when changing layouts.
- Distinguish the reference, operator-accepted sightings, pending candidates, rejected sightings, gaps and inferred travel. Keep **Review next**, accept, reject, undo and save nearby. Separate change/unlock from primary actions and protect unsaved decisions.
- Unify **Print or export journey** and **Export journey map** behind one action. Preview the exact reviewed visits, date range, time zone, gaps and missing evidence. Explain unsaved changes before printing. Keep suggested sightings out of exports and never present inferred paths as recorded observations.
- **Check** reopen, review, undo, save and preview a route with two accepted visits and pending candidates. Verify map and export order, repeated camera visits, no published map, unavailable clips and narrow screens.

### EDIT-033 | Find previous investigations quickly

- Add keyword search, date, camera, mode, status and saved-journey filters. Group by submission day in site time with Today, Yesterday and dated sections. Support optional names, pins and a saved-journeys shortcut.
- Show recording interval separately from submission time, camera count, mode, outcome, available match count and **View results** or **Open saved journey**. Move job counts into details, fix the literal question-mark separator and avoid showing unknown counts as zero. Never recover expired query photos for thumbnails.
- **Check** distinguish repeated identical prompts and image-only runs. Open a result and return to the same filter, page and scroll position. Renaming must preserve original query and audit information.

### EDIT-034 | Give footage more room on Cameras

- Retain 1, 4 and 8 tiles. Offer 9, 16 and 25 where practical, a wall fullscreen mode, double-click expansion and an equivalent button/keyboard action. Overlay camera name and location without covering essential footage. Move quality and secondary controls under settings.
- Group date, shared clock, timeline, gap markers, speed, restart and **Pause playback**. Keep individual player controls. Distinguish archive playback from live video and pausing playback from pausing indexing.
- **Check** synchronization after seeking, speed changes, expansion, paging and late starts. Show buffering and missing footage per tile. Limit simultaneous decoding, use lighter previews or paginate if needed. Measure CPU, memory, dropped frames and clock drift before promising a wall size. A 25-tile layout does not establish 25 simultaneous streams.

### EDIT-035 | Guide operators through camera map editing

- Group tools into **Build map**, **Suggestions** and **Versions**. On an empty map guide users to place cameras, connect them, then review and publish. Offer automatic arrangement with preview and undo. Keep list editing available.
- Support dragging between nodes or selecting two cameras, including keyboard access. Explain one-way travel, overlapping views and realistic travel times with examples. Preserve visible arrowheads and trackpad zoom. Hide diagram-only tools in list view.
- Keep draft state, published version and **Use this map for search** distinct. Explain why activation is unavailable. Separate one-time suggestions from ongoing suggestions and show cost before generation. Suggestions require review and never replace the active map silently.
- **Check** an empty map, a dense map, a saved unpublished edit, disabled map use and version restoration. Verify new searches use only the enabled published version and historical reviews retain their original context.

### EDIT-036 | Show indexing activity without overwhelming Setup

- Keep recording folders, compact progress, searchable camera list and advanced settings. Filter by state, put active work within reach and retain bulk controls. Label toggles **Index this camera** and explain that playback and already indexed footage remain available. Separate reset/delete actions and preview their effects.
- Put a compact site-wide status in the header linking to Setup. Show searchable percentage, active camera and stage, elapsed time and completed steps. Keep per-camera tracking, photo and text durations expandable. Explicitly label sample totals, typical time per video minute and current segment time.
- Distinguish footage remaining from wall-clock time. Estimate completion only with sufficient recent comparable samples and an active schedule. Explain uncertainty. Show last successful update, stale data, worker offline, queue, paused, storage blocked and no schedule with relevant recovery actions.
- **Check** leave the details open through a stage change and segment completion without reloading. Verify status across tabs, pause/resume, disconnected worker and recovery. The percentage changes only as footage becomes searchable. An elapsed timer alone cannot prove worker activity.

### EDIT-037 | Make all seven destinations discoverable

**Observed.** At 390 px the navigation had 370 px visible for 713 px of tabs. History was partly visible and Camera map, Setup and Storage extended beyond the initial view.

- Provide a labelled **More** menu or compact navigation drawer. Show the active destination and site at all widths. Keep indexing status reachable without covering controls. Use consistent tab names and clear back links.
- Keep demo and QA sites out of the ordinary operator picker using explicit site classification or access rules. Never delete them or infer access from site names. Show searchable authorized sites and a clear switch confirmation for unsaved work.
- **Check** reach every destination without discovering a hidden swipe. Test keyboard, touch, browser Back, deep links, long site names and zoom. Confirm production users cannot accidentally operate on test data.

### EDIT-038 | Preserve work across detours and failures

- Preserve the working search-draft behaviour from EDIT-012. Keep filters, selected camera, paused time, result scroll position, map viewport, unsaved edits and review selection on ordinary tab changes. Scope state to the active user and site.
- When Coverage, playback or History opens another investigation, offer a separate draft or a clear return path. Refresh data in place. Warn before replacing unsaved work. Respect expiry and clear sensitive temporary state on logout or site change.
- **Check** start a draft, open a saved journey, visit Setup, return and open an interval from Coverage. Verify both scopes remain distinct. Test Back, refresh, network interruption and switching sites. Never restore another site's photo or evidence.

### EDIT-039 | Explain usable storage and safe cleanup

- Say **Search storage limit**, **Server storage**, **How long to keep search data** and **Clean up search data**. Show remaining site allowance and free disk above reserve separately. Explain which currently limits indexing. Avoid presenting shared free space as guaranteed capacity.
- Visualize measured search features and thumbnails. Show other generated data only where measured, separating shared database totals from site usage. Label forecasts with assumptions and avoid misleading precision on a short demo archive.
- Preview affected cameras, dates, estimated space reclaimed, lost search coverage and impact on saved evidence. Keep original recordings explicitly protected. Require confirmation and show the result or recovery action.
- **Check** healthy, near-limit, low-disk and unknown-size states. Cancel a cleanup preview without changing anything. Test actual cleanup only with disposable data and confirm original recordings remain intact.

### EDIT-040 | Use consistent language and accessible feedback

- Format dates as **25 Dec 2026, 12:43:03 PM** with site time zone. Keep seconds when boundaries matter. Replace raw ISO strings in scope chips and review summaries. Make removal controls describe the exact filter they clear.
- Use plain, consistent states such as **Searchable**, **Watch only**, **Preparing**, **Waiting**, **Paused**, **Needs attention** and **Completed**. Explain the difference between a completed job and searchable footage. Use meaningful labels for icons, singular/plural counts and actions.
- Provide loading, empty, stale, offline, retry and success messages near the affected control. Keep warnings visible with details closed. Preserve focus, visible keyboard outlines, contrast, touch targets and text cues alongside colour. Announce important changes without reading every timer tick.
- **Check** keyboard-only navigation, screen-reader labels, 200% zoom, narrow and desktop layouts, long names, date boundaries and recovery after a failed request.

#### Acceptance before closing this review

Use local Sequence 1 for functional checks and clearly labelled 22/25-camera fixtures for layout. Verify actual Sequence 2 camera count, throughput and synchronization separately when the archive arrives. Do not claim dataset results from fixtures.

Ask an unfamiliar operator to connect a disposable folder, explain partial coverage, find an active stage, pause indexing for one camera, select someone from playback, run all three search modes, identify the active map, reopen and export a reviewed journey and preview cleanup. Record unaided completion, time, wrong turns and help needed. Repeat failed tasks after changes. Record the owner review of the revised build and both local acceptance decisions before M16.

## Recommended implementation order for EDIT-001 through EDIT-011

1. Apply the branding and navigation change. Establish the shared camera, location and recording-time model in installation and Setup.
2. Build synchronized preview and structured search controls using the same camera IDs and site clock. Preserve Coverage and History throughout.
3. Repair evidence access, verify scheduled ingestion and enforce indexed-only search before starting the camera map.
4. Build the manual Camera map editor and versioned layouts. Make it usable with zero indexed footage.
5. Add person locking, expanded investigation, journey review and export on the manual map. Clarify storage and retention before retaining new evidence.
6. Add retention and capacity controls, prepare the offline showcase and qualify continuous indexing separately.
7. Add optional map generation, measure its reliability and storage cost, then enable incremental draft updates. Manual operation should remain usable independently.

Use Sequence 1 development footage for iteration under EDIT-001. Keep the held-out test period separate. Demonstrate the revised workflow with all verified Sequence 2 cameras. The existing inventory lists 22 Sequence 2 camera folders, so confirm actual coverage before advertising 25 cameras.

## To clarify

Add new items below as the product review continues. Use `Proposed` until the user agrees. Once agreed, move the point into **Agreed decisions**, keep its reserved ID or assign the next unused `EDIT-NNN` ID, and state what evidence will make it complete.

| Topic | Question or proposed change | Status |
|---|---|---|
| Synchronized preview | Start at the first covered instant of the selected day and show gaps on a shared clock. Measure the practical number of simultaneous previews. | Proposed default |
| Automatic map updates | Keep suggestions separate until accepted into the draft. Publishing and enabling map use remain independent under EDIT-015, EDIT-016 and EDIT-022. | Supersedes earlier proposal |
| Reference photos | Start with one photo and one selected person per search. Keep the query temporary and require reattachment for an expired rerun. Decide whether multiple photos are needed later. | Proposed default |
| Journey retention | Decide whether locks survive browser restarts and how long reviewed journeys and supporting images should remain available. | Open |
| Export | Start with PNG and PDF. Decide whether structured exports and optional images are needed. | Proposed default |

## Change history

| ID | Decision | Date |
|---|---|---|
| EDIT-001 | Use Sequence 1 for model development and held-out testing, and Sequence 2 as the separate multi-camera showcase set, subject to full-data and timestamp verification. | 2026-12-26 |
| EDIT-002 to EDIT-006 | Record branding, archive installation, camera administration, synchronized previews and the decision to preserve Coverage and History. | 2026-12-26 |
| EDIT-007 to EDIT-011 | Record structured search controls, visual map editing, optional graph generation and updates, clearer storage management and exportable person journeys. | 2026-12-26 |
| EDIT-012 to EDIT-019 | Record the post-R7e operator walkthrough, tab continuity, automatic indexing, map controls, storage, journey review and 22-camera requirements. | 2026-12-27 |
| EDIT-020 to EDIT-024 | Record image and text search, the simplified Setup, map tools and Storage, and first-time usability findings across all seven tabs. | 2026-12-28 |
| EDIT-025 | Fix recovery after photo detection and combined search timeouts during the owner review. | 2026-12-28 |
| EDIT-026 | Clarify camera coverage, recording gaps and playback and search actions during the owner review. | 2026-12-28 |
| EDIT-027 | Explain indexing readiness and schedule the remaining preview footage. | 2026-12-28 |
| EDIT-028 to EDIT-040 | Owner reviewed the seven-tab improvements, saved journeys and navigation. Scheduled in the R10 plan before M16. | 2026-12-28 |
| EDIT-041 to EDIT-048 | Pre-R10k hands-on operator review across all seven tabs, isolated `0030` backend, responsive viewports and D-01 re-verification. | 2026-12-29 |
| EDIT-041, EDIT-042 (R11a) | Implemented browser storage resilience (`web/browser-storage.ts`, including deletion/prefix recovery across transient outages) and operator-mode `0030` verification on isolated preview (`http://127.0.0.1:5178`), preserving baseline findings below. | 2026-12-29 |

## Pre-R10k operator review — usability and functional findings

### Environment and review scope

- **Date:** 2026-12-29
- **Git revision reviewed:** Branch `projectV2` at `6a36f3d` (R10j; prior `cd6a0f9` R10i, `9781463` R10h), including uncommitted working-tree changes in `web/archive.tsx`, `web/archive.css`, `scripts/processing/workspace_navigation_browser.py`, and untracked `scripts/processing/sidebar_map_browser.py` (`git diff --stat`: `+416/-73` lines).
- **Primary preview (`http://127.0.0.1:5177/?site=1c239d67-8175-4d63-a8c0-9b4db5de2f4a`):** Frontend container `personreid-local-web-1` serves the current working-tree build (`EDIT-039`/`040`, collapsible sidebar, searchable `SitePicker`, R10e History pins/filters). Backend container `personreid-local-backend-1` (`127.0.0.1:8004`) runs PostgreSQL migration `0029_investigation_metadata`, so `GET /v2/sites` returns `200` with 15 mixed walkthrough/demo/QA/SCOUT sites and omits `X-Site-Access-Mode` and `site_kind`.
- **Isolated current-code preview (`http://127.0.0.1:5198/`):** Reverse proxy to `127.0.0.1:8058` running image `personreid-r0-backend` with host `app/` and `alembic/` mounted read-only, cloned `r8c_testing` PostgreSQL database (`pre_r10k_qa`) upgraded `0027 -> 0030_archive_site_classification`, copied 111.59 MiB disposable `r8b-qa-42fd5b51` archive + disposable 2-camera Setup folder, and native CPU `.venv-worker`.
- **Dataset and browser:** Local SCOUT Sequence 1 eight-camera site (`1c239d67-8175-4d63-a8c0-9b4db5de2f4a`, read-only) plus isolated disposable 3-camera `r8b-qa-42fd5b51` (`37bad73f-500e-4720-a3d1-bc61d77ced14`) and newly created disposable sites. Microsoft Edge via Playwright at `1440 × 900`, `1366 × 768`, `1440 × 360` (short desktop), `720 × 450` (200% zoom viewport simulation), and `390 × 844` (emulated touch via `has_touch=True`).

### Seven-tab summary

| Tab / Area | Features exercised | Outcome | Biggest operator difficulty / finding | Priority |
|---|---|---|---|---|
| Cameras | 1/4/8/9/16/25 layouts, paging, Expand / Back to grid, Restart, Pause all, 2× speed, seek, gap tiles, `Play footage` dialog, `Find this person` (hover, keyboard, touch, crop, retry, cancel) | Partial fail | `Play footage` (`Camera 2 · 12:45:00`) stayed `readyState: 0` past 5 s due to synchronous 960p re-encoding (`EDIT-043`) | P1 |
| Coverage | Recording date, recorded hours vs full day, 5 mutually exclusive readiness counters, `Can watch`, minute/camera filters, `Clear filters`, `Search this interval` + return | Pass with friction | Action buttons (`Latest date`, `Show incomplete cameras and gaps`, `Show full day`, `Check indexing`) render with 0 border/background/padding like plain text (`EDIT-046`) | P2 |
| Search & results | Text-only, photo-only (upload + paused frame), combined, D-01 cold/warm timings, dblclick guard, manual crop, invalid file, missing date, conflict date, overnight, zero footage, follow-ups, `Why this result?` | Partial fail | Prompt dates like `24 December 2026` do not trigger date conflict with `2026-12-25` picker (`EDIT-044`); duplicate `Set date and time` & `0% searchable` at `<1%` (`EDIT-046`, `EDIT-047`) | P1 |
| History, Lock & Journey | History list, R10e `Pin search` / `Pinned searches` / filter form / `Rename` UI, reopen without new search, Lock person, Review/Accept/Reject/Undo/Save/detour, `Save and preview` vs `Preview last saved review`, PNG/PDF export | Partial fail | Export preview/PNG/PDF still formats dates as `25/12/2026, 12:46:04 pm IST` (`EDIT-045`); tiny `35×65 px` distant crops appear gray and duplicate `cam_0` export labels lack location (`EDIT-048`) | P1 |
| Camera map | Diagram/List toggle, zoom, drag, Undo/Redo, auto-arrange, tab detour + sidebar collapse draft preservation, Save draft, `Review changes` -> `Publish map`, `Use this map for search`, `Version history` | Pass | Verified draft isolation across detours/collapse, publication, active switch, and Search plan; minor copy wording differences across map tools | P3 |
| Setup & indexing | Create site, folder browser (`Change` / `Choose folder`), nonexistent folder error, first-frame preview, live worker `0 -> 12/24 s` (`50%`) progression, camera switch, `Check registered files` | Partial fail | Literal `?` in `Check registered files` (`0 missing ? 0 changed ? 0 need review`) and legacy `DD/MM/YYYY` / tz-missing timestamps (`EDIT-045`); full-width stacked folder buttons (`EDIT-046`) | P1 |
| Storage | All 4 labelled areas, reserve/allowance math, dirty Retention preservation, cleanup preview & cancel, reset preview & cancel, simulated low-disk / exhausted limit / unknown disk states | Partial fail | `aria-label="Review cleanup"` mismatches visible `"Preview cleanup"` text (`EDIT-045`); note `R10j` isolated cleanup+rebuild passed separately and destructive run was not repeated on `5177` | P2 |

### Cross-tab, navigation and shared header findings

- **Pass:** Searchable `SitePicker` (`Find site...`) filters mixed-case queries cleanly without navigating while typing, shows `No sites found` on misses, supports `ArrowUp`/`ArrowDown`/`Enter`/`Escape` (restoring focus to `.siteTrigger`) and touch taps, and closes on outside click; desktop collapsible sidebar (`210 px -> 68 px`) keeps logo/toggle sticky on scroll, focuses the toggle on switch, shows unclipped tooltips on hover/focus, and persists across reloads; `1440 × 360` scrolls nav independently; `390 × 844` touch drawer (`Menu` -> 7 items -> `ArrowDown`/`End`/`Escape` -> focus restored) and `720 × 450` simulated 200% zoom have zero horizontal overflow; isolated `0030` operator mode hides classified `demo`/`qa` sites, returns HTTP `403` on `/v2/sites/{id}*`, and blocks restricted deep links with `"Site unavailable or restricted"` and no fallback; rapid site switch ignores delayed prior-site `/archive`; 503 site refresh recovers via `Try again`; Coverage interval / History / Paused frame return paths keep original Search drafts isolated.
- **Confirmed defects found across tabs:**
  - **Uncaught storage exceptions (`EDIT-041`):** Blocking `localStorage` throws at `web/archive.tsx#L215` before the workspace mounts (only `readSidebarCollapsed`/`writeSidebarCollapsed` and `clearTemporarySiteState` handle storage errors).
  - **Primary preview backend mismatch & entry site (`EDIT-042`):** `5177` backend runs `0029`, so `/` opens empty `R1 Browser Walkthrough` instead of an ordinary operational archive.
  - **Multiple `<main>` landmarks (`EDIT-045`):** Hidden `inert` kept-alive workspaces still mount `<main>` elements in the DOM alongside the active workspace.
  - **Narrow `SitePicker` chevron alignment (`EDIT-046`):** At `390 × 844`, the `.siteTrigger` down chevron renders on the left edge opposite right-shifted site text in `p2_mobile_390.png` and `p2_mobile_site_picker.png`.

### Counts summary

- **Confirmed functional / code defects:** 5 (`EDIT-041`, `EDIT-042`, `EDIT-043`, `EDIT-044`, `EDIT-045`).
- **Usability improvements:** 3 (`EDIT-046`, `EDIT-047`, `EDIT-048`, covering multiple grouped surface improvements).
- **Blocked or pending checks:** 4 (actual browser-chrome 200% zoom via Chrome DevTools MCP blocked by missing `DevToolsActivePort`; 22/25-camera Sequence 2 throughput/sync awaiting external HDD; admin UI `SiteForm` classification dropdown visually unexercised under `ARCHIVE_ALLOW_TEST_SITES=1` browser modal; History `Rename` edit submission left read-only on `5177` / unsubmitted in automated run though button/form verified present).

---

### EDIT-041 | Handle blocked browser storage across site, draft and map state

- **Priority:** `P0` (application mount crash in restricted browser contexts; breaks access to temporary state cleanup/isolation guarantees)
- **Type & workflow:** UI defect — Shared workspace entry, Search lock state, Camera map recovery draft, Setup site redirect.
- **Tried / expected / saw:** Launched the workspace with `localStorage` mocked to throw (`SecurityError`, simulating strict privacy / blocked storage contexts), expecting the sidebar toggle and app shell to remain functional as guarded in `readSidebarCollapsed`. Instead, the app failed to toggle/mount cleanly because unguarded `localStorage.getItem("archive.site")` crashed during initial render.
- **Reproduction & frequency:** Always (`100%`) whenever browser storage (`localStorage` or `sessionStorage`) denies access (`p2_nav_layout.py`: `works_when_storage_blocked: false`).
- **Evidence:** Unguarded calls at `web/archive.tsx#L215`, `web/archive.tsx#L504`, `web/search-plan.tsx#L373`, `web/search-plan.tsx#L399`, `web/topology-map.tsx#L540`, `web/topology-map.tsx#L568`, `web/registry.tsx#L56`; contrast with guarded `web/archive.tsx#L228-L240` and `web/workspace-active.ts#L31-L41`.
- **Proposed change:** Route all `localStorage` and `sessionStorage` reads/writes/removals through shared `try/catch` storage helpers that degrade safely to in-memory defaults when storage is denied.
- **Acceptance test:** With `window.localStorage` and `window.sessionStorage` throwing `SecurityError` via Playwright `add_init_script`, load `/?site=<id>`, switch tabs, collapse/expand the sidebar, edit a map connection, and lock a result without page errors.
- **Dependencies:** Frontend only; no full dataset needed.

### EDIT-042 | Deploy migration 0030 and classify walkthrough/QA sites on primary preview

- **Priority:** `P1` (incorrect default entry workspace; ordinary preview leaks 14 QA/demo sites into the operator picker)
- **Type & workflow:** API/Deployment defect — Default `/` entry and header site picker on `http://127.0.0.1:5177`.
- **Tried / expected / saw:** Opened `http://127.0.0.1:5177/` as a first-time operator without query parameters, expecting to land on an operational camera archive (`SCOUT Sequence 1`) or an operator-only site list. Instead, `/` opened `"R1 Browser Walkthrough"` (`0% searchable · No active schedule`) and `#site-options` listed 15 walkthrough, QA, and demo sites mixed together.
- **Reproduction & frequency:** Always (`100%`) against the running `personreid-local-backend-1` (`127.0.0.1:8004`) container.
- **Evidence:** `personreid-local-postgres-1` (`personreid_r0`) sits at `0029_investigation_metadata`; `GET /v2/sites` omitted `X-Site-Access-Mode` and `site_kind`. When tested against an isolated container migrated to `0030_archive_site_classification` (`p2_nav_layout.py`), `ARCHIVE_ALLOW_TEST_SITES=0` properly returned `X-Site-Access-Mode: operator`, hid the classified `demo` site, returned HTTP `403` on all six `/v2/sites/{demo}*` API paths, and blocked restricted deep links cleanly.
- **Proposed change:** Upgrade `personreid-local-backend-1` to migration `0030`, run `scripts/data/classify_site.py` to mark demo/QA/walkthrough sites explicitly, keep `ARCHIVE_ALLOW_TEST_SITES=0` on operator previews, and consider a sensible fallback when multiple standard sites exist.
- **Acceptance test:** Opening `http://127.0.0.1:5177/` cleanly lists only standard operational site(s), emits `X-Site-Access-Mode: operator`, and returns `403` + `"Site unavailable or restricted"` on classified demo/QA site URLs.
- **Dependencies:** Primary backend container rebuild/migration and explicit operator classification of non-production rows.

### EDIT-043 | Make `Play footage` dialog start playing promptly without stalling beyond 5 s

- **Priority:** `P1` (blocked core playback workflow in Cameras `Play footage` modal)
- **Type & workflow:** API / media delivery performance defect — Cameras -> `Play footage` (`Watch` dialog).
- **Tried / expected / saw:** Filtered to `Camera 2`, set minute `12:45`, and clicked `Play footage` (`Camera 2 · 12:45:00 · Asia/Kolkata`, requesting `?offset=291.4`). Expected playable video within 1–2 seconds and usable `Find this person` once paused. Instead, the player showed a spinner over a dark frame for over 5 full seconds (`readyState: 0`, `networkState: 2`, `currentTime: 0`) while showing `"Pause to select a person."` below an unloaded frame.
- **Reproduction & frequency:** Consistent across both Pass 1 (`A3_find_cam2_play_1245`, `2 s` probe) and Pass 2 (`p2_cameras_coverage.py`, `500 ms` + `1500 ms` + `3000 ms` cumulative probes; screenshot `p2_watch_dialog_cam2.png`).
- **Evidence:** `app/api/archive_review.py#L304-L338` and `#L444`: `render()` decodes from an earlier keyframe and synchronously re-encodes the entire 15-second clip (`max_width=960`, `libx264`, `preset="veryfast"`) into `io.BytesIO()` before returning any HTTP bytes to the browser.
- **Proposed change:** Reduce time-to-first-frame for `Watch` playback (e.g., `ultrafast` / adaptive initial clip window / keyframe stream-copy or fragmented faststart delivery) and show `"Loading clip…"` instead of `"Pause to select a person."` while `readyState < 2`.
- **Acceptance test:** Opening `Play footage` on `Camera 2` at `12:45:00` reaches `readyState >= 2` (`videoWidth > 0`) in under 2 seconds and enables `Find this person` once paused on a decoded frame.
- **Dependencies:** Backend media endpoint (`app/api/archive_review.py`) and `Watch` UI (`web/archive.tsx`); verify across all codecs in Sequence 2 once delivered.

### EDIT-044 | Detect calendar date conflicts in natural English prompts and clarify `All cameras` wording

- **Priority:** `P1` (silently searches the wrong day when a natural English date conflicts with the date picker)
- **Type & workflow:** Backend prompt parser / Search review defect — Search (`POST /v2/sites/{site}/search-plans`).
- **Tried / expected / saw:** Typed `"person on 24 December 2026 wearing jacket"` in the prompt while selecting `2026-12-25` in the date picker, then clicked `Review search`. Expected the app to flag the mismatch (`Use prompt` vs `Use selection`) and explain what to change. Instead, it proceeded directly to `"Confirm Your Search"` for `25 Dec 2026` with zero conflict warning. Additionally, selecting `All cameras` in the location control still displayed `"No location was specified, so all site cameras are included."`
- **Reproduction & frequency:** Always (`100%`) whenever the prompt uses month names (`24 December 2026`) or non-ISO dates (`p2_journey_export_val.py`: `validations.conflict_dates`; `p1_search_ready.png`).
- **Evidence:** `app/search/prompts.py#L130-L165` (`_time_window` matches only `today`, `yesterday`, `past N ...`, and `\b(20\d{2})-(\d{2})-(\d{2})\b`); `app/search/prompts.py#L506-L512` (conflict check relies on `_time_window`); `app/search/prompts.py#L536-L549` (location note).
- **Proposed change:** Support natural calendar date formats (`DD Month YYYY`, `Month DD YYYY`, `DD/MM/YYYY` aligned to site conventions) in `_time_window()` so date conflicts surface reliably, and change the `All cameras` message when explicitly selected to `"Searching all site cameras."`
- **Acceptance test:** Typing `"person on 24 December 2026"` with picker `"2026-12-25"` triggers `"Which time should I use, prompt or selection?"` with working `Use prompt` and `Use selection` buttons; selecting `All cameras` omits the `"No location was specified"` warning.
- **Dependencies:** Backend parser (`app/search/prompts.py`) + unit tests; no full dataset needed.

> **Search Audit expansion (2026-12-29):** Re-reproduced 9 conflict/scope cases (`phase2_results.json`, `SEARCH-015`, `SEARCH-078`, `SEARCH-092`): natural dates (`24 December 2026`, `25 December 2026`, `Dec 25 2026`, `25/12/2026`) and bare typed clock ranges (`between 12:40 and 12:45` vs picker `12:50-12:55` in `044_time_conflict_1240_vs_1250`) failed to trigger conflict resolution and silently searched the picker values; only ISO (`2026-12-24`) and `yesterday` triggered `"Which time should I use, prompt or selection?"`. Note also `SEARCH-092` (`ALL_CAMERAS` + typed `on Camera 2`) searched all 8 cameras cleanly due to `All cameras` selection while displaying `"No location was specified, so all site cameras are included."` Extended acceptance check: bare typed ranges (`between 12:40 and 12:45`) against a differing picker range (`12:50-12:55`) and typed cameras vs explicit `All cameras` must also surface explicit conflict buttons.

### EDIT-045 | Finish `EDIT-040` date formatting, fix literal `?` separators, remove hidden `<main>` landmarks and align `Preview cleanup` label

- **Priority:** `P1` (cross-tab accessibility / WCAG 2.5.3 mismatch, landmark conflict, broken text characters, and inconsistent site-local dates in exports)
- **Type & workflow:** UI & accessibility regressions/gaps — Journey export (`archive-journey-report.tsx`), Setup (`archive-setup.tsx`), Camera map subpanels, Search paused banner, Storage (`storage-panel.tsx`), Workspace shell (`archive.tsx`).
- **Tried / expected / saw:** Inspected timestamps, separators, ARIA landmarks, and button accessible names across all seven tabs. Observed:
  1. Legacy `toLocaleString` / raw ISO dates persist in **Journey export preview**, PNG, and PDF (`25/12/2026, 12:46:04 pm IST` right beside `25 Dec 2026, 12:46:11 PM GMT+5:30`), **Setup** (`Last import 29/12/2026, 1:56:39 am` directly above `Last successful update 29 Dec 2026, ...`, plus timezone-less `Last checked 29/12/2026, 2:05:29 am`), **Search** paused-frame chip (`2026-12-25 12:46:05.800`), and Camera map generation/update/version logs.
  2. **Check registered files** renders literal question marks (`"2 checked - 0 missing ? 0 changed ? 0 need review"`), and the empty-site Setup link renders `"Set up a site and cameras ?"`.
  3. Kept-alive `hidden inert` tabs keep multiple `<main>` landmarks in the DOM simultaneously (seen when Setup and Storage were both visited).
  4. Storage's `"Preview cleanup"` button carries `aria-label="Review cleanup"`, mismatching its visible text (WCAG 2.5.3 Label in Name).
- **Reproduction & frequency:** Always (`100%`) across primary `5177` and isolated `5198` (`p1_saved_journey.png`, `p2_export_last_saved.png`, `p2_setup_reconcile.png`, `task-1233`, `task-1442`).
- **Evidence:** `web/archive-journey-report.tsx#L44-L49`, `web/archive-setup.tsx#L307,L428,L493,L500`, `web/archive.tsx#L689`, `web/map-generation.tsx#L172,L179,L532`, `web/map-updates.tsx#L60`, `web/map-versions.tsx#L133`, `web/storage-panel.tsx#L539-L561`, plus kept-alive `<main>` wrappers in `Registry`, `StoragePanel`, `TopologyMap`, and `Past`.
- **Proposed change:** Standardize all remaining timestamps via `formatSiteDateTime`, replace `?` with `·` or `→`, ensure only one active `<main>` landmark exists per view, and remove the mismatched `aria-label` (or change it to `"Preview cleanup"`) on Storage's cleanup preview button.
- **Acceptance test:** Only one `<main>` element exists in the active DOM across tab switches; zero `DD/MM/YYYY` strings or literal `?` separators appear in exports, Setup, or map panels; `getByRole("button", { name: "Preview cleanup" })` matches the button cleanly.
- **Dependencies:** Frontend only; no full dataset needed.

### EDIT-046 | Fix plain-text Coverage buttons, `<1%` rounding, narrow SitePicker alignment and Setup button layout

- **Priority:** `P2` (recurring first-time operator hesitation and misleading `0% searchable` summary)
- **Type & workflow:** Usability friction — Coverage, Search summary, Setup, and 390 px header.
- **Tried / expected / saw:**
  1. On Coverage (`p1_coverage_1440.png`, `p2_coverage_partial_r8b.png`), `Latest date`, `Show incomplete cameras and gaps`, `Show full day`, and `Check indexing` have `border: 0px`, `background: rgba(0, 0, 0, 0)`, `padding: 0px`, and standard dark body ink (`rgb(19, 47, 54)`), making clickable controls look like static captions.
  2. When 96 of 25,944 requested seconds (`0.37%`) were searchable across all 3 cameras on `r8b-qa` (`p1_iso_combined_results.png`), the header read **`0% searchable`** even though `96 s` returned `20` matches.
  3. Setup labels the Storage link `"Storage and retention"` instead of `"Storage"` (`EDIT-024`) and stretches `Rescan folder`, `Check registered files`, and `Check worker access` to full ~900 px card width (`p2_setup_reconcile.png`).
  4. On `390 × 844` mobile (`p2_mobile_390.png`, `p2_mobile_site_picker.png`), the full-width `.siteTrigger` shows the down chevron on the left while the site name pushes right.
- **Reproduction & frequency:** Always (`100%`) in `p2_cameras_coverage.py`, `p1_iso_combined_results.png`, `p2_setup_reconcile.png`, and `p2_mobile_390.png`.
- **Evidence:** Computed button styles from `p2_cameras_coverage.py`; `p1_iso_combined_results.png`; `web/indexing-panel.tsx` Setup link; `web/archive.css#L741`.
- **Proposed change:** Style Coverage action buttons as compact secondary controls/links; display `<1% searchable` whenever `ready_seconds > 0` and rounded percent would be `0`; rename Setup's link to `"Storage"` and lay out folder check buttons in a compact wrapping row; ensure `.siteTrigger` keeps text left-aligned and chevron on the right at `<=960 px`.
- **Acceptance test:** All Coverage controls have visible button/link affordances; searching a scope with `0 < ready / requested < 0.005` displays `<1% searchable`; 390 px `SitePicker` chevron sits on the right trailing edge.
- **Dependencies:** Frontend CSS/TSX only.

### EDIT-047 | Deduplicate Search `Set date and time` button, align submit wording and assist overlapping boxes

- **Priority:** `P2` (duplicate action causes hesitation; overlapping person boxes can intercept pointer clicks)
- **Type & workflow:** Usability friction — Search form/review & photo person selector.
- **Tried / expected / saw:** Submitting a vague prompt without dates (`"A person wearing a blue jacket."`) renders **two** identical `Set date and time` buttons (`form.prompt-form` and `.plan-result`, confirmed by Playwright strict-mode collision in `task-1347`). Once ready, the review heading says `"Confirm Your Search"` / `"Confirm your search"` while the primary CTA says `"Search indexed footage"` (not matching `EDIT-030` `"Start search"` wording). On crowded paused frames, clicking box `Select person 1` directly can be intercepted by overlapping `Select person 10` (`task-1425`), whereas `Choose number 1` works reliably.
- **Reproduction & frequency:** Always on dateless vague prompts (`p1_search_vague.png`) and overlapping SCOUT detection boxes (`task-1425`).
- **Evidence:** `web/search-plan.tsx#L1149,L1175,L1218,L1510`; `p1_search_vague.png`; `p1_search_ready.png`; `task-1347` & `task-1425` logs.
- **Proposed change:** Avoid repeating identical `Set date and time` buttons directly underneath the builder button (e.g., focus/highlight the date bar or label the clarification CTA `"Choose date and time below"`), align `"Confirm your search"` with the submit button text, and add a brief helper hint pointing users to the number row whenever overlapping detection boxes are present.
- **Acceptance test:** Only one primary `"Set date and time"` / unique clarification label appears on missing-date plans; heading and submit button use consistent action phrasing; numbered selection cleanly resolves overlapping boxes.
- **Dependencies:** Frontend (`web/search-plan.tsx`, `web/photo-picker.tsx`).

> **Search Audit expansion (2026-12-29):** Reproduced on `Camera 0` (`12:42:13.100`, `phase2_results.json`): 16 detections produced tiny overlapping overlays (`Select person 11` at `9 × 22 px`, `Select person 10` at `8 × 22 px`, `Select person 7` at `15 × 21 px`), where direct Playwright `click(trial=True)` timed out on `Select person 7` and `Select person 11`, while keyboard focus on `Choose number 10` (`Person 10`) -> `Use this person` sent exact crop `583,431,602,481` and touch (`390 × 844`) `Choose number 2` -> `Use this person` sent `347,158,369,199`. Duplicate `Set date and time` count (`2`) and button-click preview/select step also confirmed (`Choose number X` previews `Person X` and requires `Use this person` when overlay boxes don't trigger click directly). Extended acceptance check: tiny `< 24 px` detection boxes enlarge hit targets or route users directly to `Choose number X`, and clicking a number button works consistently across mouse, keyboard, and touch.

### EDIT-048 | Improve low-resolution crop clarity, saved-journey loading state and duplicate camera names in exports

- **Priority:** `P2` (first-time operator may mistake valid distant crops for broken images or misread duplicate camera nodes on exported maps)
- **Type & workflow:** Usability improvement — Journey review & PNG/PDF export (`web/journey-review.tsx`, `web/archive-journey-report.tsx`).
- **Tried / expected / saw:** Reopened the saved journey (`Camera 3 -> Camera 4`) on `5177` (`p1_saved_journey.png`). Both crop boxes looked like blank gray rectangles, though network inspection (`p2_search_history_journey_d01.py`) proved `ee612df1-...` returned HTTP `200 image/jpeg` (`1,509 B`, `35 × 65 px` distant concrete crop). On initial saved-journey fetch, the header briefly displays `"Check the dates and cameras below, then select Review indexed coverage."` even though it is an already-saved journey. In the PNG/PDF export (`p2_export_last_saved.png`), two distinct cameras sharing the name `cam_0` both render as `cam_0` on the route diagram without their location qualifier.
- **Reproduction & frequency:** Always for tiny uniform-background crops (`35×65 px`), during async saved-journey fetch, and on sites with duplicate camera names (`r8b-qa-42fd5b51`).
- **Evidence:** `p1_saved_journey.png`, `p2_export_last_saved.png`, `p2_search_history_journey_d01.py` (`saved_journey_crop_states`), `web/journey-review.tsx#L484`, `web/archive-journey-report.tsx#L120-L125`.
- **Proposed change:** Show `"Loading saved journey…"` instead of `"Check the dates and cameras below…"` while fetching an existing `savedId`; render a crisp frame border/subtle background contrast with a `"Small distant crop — play footage to inspect"` note when `naturalWidth < 48`; include location or short ID on export diagram nodes whenever camera names collide (matching `web/storage-panel.tsx#L652`).
- **Acceptance test:** Reopening a saved journey shows `"Loading saved journey…"` while loading; distant `<48 px` crops clearly distinguish loaded frames from missing (`410`) evidence; duplicate camera names show location/short ID on exported diagrams.
- **Dependencies:** Frontend (`web/journey-review.tsx`, `web/archive-journey-report.tsx`).

### Cross-reference to R10d D-01 (Photo search timing and hang re-check)

- Executed on isolated `pre_r10k_qa` (`37bad73f...`) with native CPU `.venv-worker`:
  - **Worker startup `503` recovery:** Firing `POST /search-photo/detect` during worker import triggered HTTP `503` at `5.227 s` and rendered `"Retry detection"` cleanly without losing the photo.
  - **Cold uploaded photo-only (`20` results):** `POST /search-photo/detect` `8.551 s`, `PUT /search-photo` `0.054 s`, `POST /search-plans` `0.292 s`, `submit` `1.101 s` (`202`), `results` `9.354 s`.
  - **Warm uploaded combined with `dblclick` (`20` results, 1 submit):** `detect` `1.766 s`, `select` `0.060 s`, `plan` `0.259 s`, `submit` `0.457 s` (`202`), `results` `9.576 s`.
  - **Warm paused-frame photo-only (`20` results):** `detect` `1.211 s`, `select` `0.078 s`, `plan` `0.396 s`, `submit` `0.724 s` (`202`), `results` `4.105 s`.
  - **Warm paused-frame combined (`20` results):** `plan` `0.458 s`, `submit` `0.690 s` (`202`), `results` `2.278 s`.
  - **Verdict:** **Zero** hangs >60 s observed on `POST /search-plans` (`0.259–0.458 s`); D-01 remains in the final R10k regression checklist for Sequence 2 load testing.

### Prioritized action plan

1. **Must fix before R10k acceptance:**
   - **EDIT-041** — Guard all remaining `localStorage`/`sessionStorage` access against `SecurityError`.
   - **EDIT-042** — Upgrade primary preview backend to `0030` and classify walkthrough/QA sites (`ARCHIVE_ALLOW_TEST_SITES=0`).
   - **EDIT-043** — Eliminate >5 s `Watch` dialog buffering stall on `Play footage` (`app/api/archive_review.py#L304-L338`) and avoid misleading `"Pause to select a person."` while `readyState < 2`.
   - **EDIT-044** — Support natural English date parsing (`24 December 2026`) in conflict detection and fix `"No location was specified"` when `All cameras` is chosen.
   - **EDIT-045** — Finish `EDIT-040` site-local date formatting (Journey export, Setup, Search banner, Camera map logs), replace literal `?` in `Check registered files` / empty Setup link, keep one active `<main>` landmark, and align `Preview cleanup` label.
2. **Recommended before M16:**
   - **EDIT-046** — Give Coverage controls button/link styling, show `<1% searchable` instead of `0%` when `ready > 0`, rename Setup's `"Storage and retention"` link to `"Storage"`, compact folder buttons, and fix 390 px `SitePicker` chevron alignment.
   - **EDIT-047** — Remove duplicate `Set date and time` button on missing-date plans, align Search heading with CTA, and highlight numbered buttons when boxes overlap.
   - **EDIT-048** — Fix saved-journey loading copy, label tiny `<48 px` crops clearly, and disambiguate duplicate camera names in exported diagrams.
   - Exercise History `Rename` edit end-to-end and admin `SiteForm` classification dropdown UI once `0030` is live on the primary stack.
3. **Later enhancements:**
   - Stream/range-seek MP4 playback directly where source H.264/MP4 profile matches browser MSE/HTML5 support to cut CPU transcoding during wall/dialog playback.
   - Consider allowing multi-photo queries and batch month-wide search splitting if Sequence 2 customer workflows need them.
4. **Pending evidence or human checks:**
   - **Actual 200% browser-chrome zoom** via Chrome controls (Edge/Playwright `DevToolsActivePort` was unavailable to the browser subagent; only `720 × 450` viewport simulation ran).
   - **Sequence 2 (22/25 cameras) full archive verification** on physical external HDD (wall decoding at 22 feeds, clock skew across feeds, throughput, peak RAM/disk, map suggestion accuracy, and R7e warm latency targets).
   - **First-time human operator usability trial** without coaching (`R9h` / `R10k`; this review is agent-led QA).
   - **Full-lifecycle destructive storage cleanup + worker rebuild** on the primary-style 8-camera setup (verified on isolated `r8c_testing` `cam_0` in R10j; kept preview/cancel only on `5177` during this pass).

---

## Pre-R10k Search review — prompt understanding, responses and retrieval

### Scope, baseline & methodology (2026-12-29)

- **Git revision & uncommitted files:** Branch `projectV2`, HEAD `6a36f3d` (R10j), including working-tree changes in `web/archive.tsx`, `web/archive.css`, `scripts/processing/workspace_navigation_browser.py`, and `scripts/processing/sidebar_map_browser.py`. Only `docs/guides/EDIT.md` and [SEARCH_PROMPT_AUDIT.md](../../archive/project-history/reports/SEARCH_PROMPT_AUDIT.md) were created/updated for this Search audit.
- **Environment & isolation:** Primary preview (`http://127.0.0.1:5177/?site=1c239d67-8175-4d63-a8c0-9b4db5de2f4a`, backend `0029`, see `EDIT-042`) left untouched. All browser tests executed on an isolated `0030` clone (`http://127.0.0.1:5199/`, `search_audit_qa`, `X-Site-Access-Mode: operator`) with read-only SCOUT Sequence 1 footage (`12:40:04`–`13:00:00 IST`, 8 cameras, 14,206 crops) and native CPU `.venv-worker`.
- **Execution totals:** **165** standalone prompts (`SEARCH-001`..`SEARCH-165`: **61 PASS**, **34 PARTIAL**, **70 FAIL**, **0 BLOCKED**, **0 NOT RUN**; **155** planned via `POST /search-plans` + **1** HTTP 500 crash [`SEARCH-085`], **62** submitted, **62** retrieved), **20** multi-turn conversations (`CONV-001`..`CONV-020`: **2 PASS**, **5 PARTIAL**, **13 FAIL** across **54** initial + **22** PM-clarified turns), **18** `D-01` cold/warm runs (`17/18` completed; `warm_paused_photo_2` hit wall seek timing), and **12** visual anchor checks (`OBS-01`..`OBS-12`).
- **Cross-references without duplication:** `EDIT-041` (storage isolation), `EDIT-042` (`0030` primary mismatch), `EDIT-043` (`Play footage` 2 s `readyState: 0` reproduced on Search result cards), `EDIT-044` (expanded above), `EDIT-045` (paused banner ISO timestamp), `EDIT-047` (expanded above), and **`D-01`** (`0` planning hangs > 60 s across `6/6` cold `0.105–0.203 s` and `11/11` warm `0.092–0.185 s`; keep in R10k regression checklist for Sequence 2).

### EDIT-049 | Parse typed camera names, aliases, and camera exclusions instead of silently searching all cameras

- **Priority:** `P1` (wrong investigative scope — operator explicitly names `Camera 0`, `cam 2`, `cam_7`, `Camera 1, 2 and 5`, or `except Camera 0`, and Search silently queries all 8 cameras)
- **Related cases:** `SEARCH-045`, `049`, `054`, `079`, `080`, `081`, `082`, `087`, `088`, `090`, `092`, `094`, `099`, `100`, `101`, `104`, `165`; `CONV-001`, `005`, `008`, `010`, `016`.
- **Observed vs expected:** `_locations()` matches `archive_locations` only and ignores `archive_cameras` names/aliases completely. `Person in black jacket on Camera 0` (`SEARCH-079`) and `bright red hoodie and blue jeans on Camera 2` (`SEARCH-165`) both returned top hits from `Camera 2`, `Camera 7`, `Camera 4`, `Camera 0`, and `Camera 1` across all 8 feeds (`OBS-05` missed top 5 in `SEARCH-165`, then jumped to rank #2 when Camera 2 was selected manually via `Change cameras`). `in Camera 7` (`SEARCH-049`) triggered a false unknown-location block, and `on Camera 99` (`SEARCH-090`) searched all 8 cameras instead of warning `"Camera 99 does not exist"`.
- **Reproduction & evidence:** `100%` across 18 test cases (`catalogue_checkpoint.json`, `app/search/prompts.py#L230-L365`, `web/search-plan.tsx` lacks pre-plan camera checkboxes under `Set location`).
- **Proposed change:** Parse camera names/aliases (`Camera N`, `cam N`, `cam_N`, ranges/lists, `except Camera N`) into `camera_ids`, clarify nonexistent cameras (`Camera 99`), expose camera checkboxes directly under `Set location`, and block or confirm before widening when no named camera matches.
- **Acceptance test:** `"Person in red sweater on Camera 7 between 12:54 PM and 12:56 PM on 2026-12-25"` shows `1 camera` (`Camera 7`) in Review and returns exclusively Camera 7 matches; `"on Camera 99"` asks the operator to choose a valid camera instead of searching all 8.
- **Responsible area:** Parser (`app/search/prompts.py`), refinement (`app/search/refinement.py`), UI (`web/search-plan.tsx`). Requires no full dataset.

### EDIT-050 | Return clear empty-location guidance instead of HTTP 500 when a typed location has zero cameras

- **Priority:** `P1` (repeatable HTTP 500 server crash on valid site location)
- **Related cases:** `SEARCH-085` (`"Person in red jacket in R2 demo entrance"`).
- **Observed vs expected:** Expected `"Location R2 demo entrance has no assigned cameras. Assign cameras in Setup or choose another location."` Instead, `POST /search-plans` returned HTTP `500` (`Error: Request failed (500)`).
- **Reproduction & evidence:** `100%` reproducible whenever a typed location exists in `archive_locations` with 0 assigned cameras (`app/search/prompts.py#L552-L554` only checks `not camera_ids` when `if area:` is set; `search_plans.py#L476` passes `camera_ids=[]` to `PlanRequest` where `min_length=1` raises unhandled Pydantic `ValidationError`).
- **Proposed change:** Validate `not camera_ids` inside `prompts.py` for both prompt-parsed locations and UI `area` selections before creating a `PlanRequest`, and render a clear clarification message.
- **Acceptance test:** Reviewing `"Person in red jacket in R2 demo entrance on 2026-12-25 from 12:45 PM to 12:50 PM"` returns HTTP `200` with `status: "clarification"` and `"No cameras are assigned to R2 demo entrance. Choose another location or assign cameras in Setup."`
- **Responsible area:** Parser / API (`app/search/prompts.py`, `app/api/search_plans.py`). No full dataset needed.

### EDIT-051 | Fix scope inversion on `outside <Location>` exclusions

- **Priority:** `P1` (exact opposite camera scope executed — privacy/evidence boundary inversion)
- **Related cases:** `SEARCH-086` (`"Person in yellow hoodie everywhere outside Staircase"`).
- **Observed vs expected:** Expected Cameras 1–7 (`Staircase` excluded). Actual UI and API executed **1 camera (`Camera 0 / Staircase` only)** because `prompts.py#L285` excludes only `(exclude|excluding|except|without)` and omitted `outside`.
- **Reproduction & evidence:** `100%` reproducible (`catalogue_checkpoint.json` `SEARCH-086`, `app/search/prompts.py#L283-L287`).
- **Proposed change:** Add `outside` / `excluding` / `other than` / `not in` to location exclusion matching in `_locations()` and verify resulting `included_camera_ids` excludes `Staircase`.
- **Acceptance test:** `"Person in yellow hoodie everywhere outside Staircase on 2026-12-25 from 12:44 PM to 12:46 PM"` proposes `7 cameras` (Cameras 1–7) and excludes `Camera 0 / Staircase`.
- **Responsible area:** Parser (`app/search/prompts.py`). No full dataset needed.

### EDIT-052 | Stop spurious `"could not match that place"` clarifications on clothing phrases, shades, and clock prepositions

- **Priority:** `P1` (blocks 17+ valid everyday searches before review)
- **Related cases:** `SEARCH-001`, `010`, `043`, `046`, `048`, `049`, `051`, `055`, `056`, `058`, `059`, `062`, `095`, `115`, `117`, `135`, `142`; `CONV-007` (T3).
- **Observed vs expected:** `_locations()` flags any word after `in|at|near|around|by|inside|outside` not in `LOCATION_WORDS_TO_IGNORE` as an unknown place, blocking `"Person in dark jacket"` (`in dark`), `"man in blak jeens"` (`in blak`), `"chap in a navy jumper"` (`in navy`), `"at noon"` (`at noon`), `"at midnight"`, `"around half past twelve"`, and `"in Camera 7"` (`in camera`).
- **Reproduction & evidence:** `100%` across 17 cases (`app/search/prompts.py#L40-L63,L346-L358`).
- **Proposed change:** Replace naive preposition regex with explicit known-place/time/descriptor filtering: ignore color modifiers (`dark`, `light`, `bright`, `navy`, `khaki`, `grey`), time expressions (`at noon`, `at midnight`, `around half past`), camera references, and general scene words unless a capitalized/place-noun candidate (`East Wing`, `East Lobby`) appears.
- **Acceptance test:** `"Person in dark jacket on 2026-12-25 from 12:41 PM to 12:45 PM"` and `"chap in a navy jumper at noon on 2026-12-25"` both proceed without unknown-location clarifications.
- **Responsible area:** Parser (`app/search/prompts.py`). No full dataset needed.

### EDIT-053 | Parse `:ss` seconds, `before`/`after`, and missing `from`; fix bare `12:xx` AM/PM blocking follow-ups

- **Priority:** `P1` (silent 24-hour expansion on timed prompts and blocked conversational follow-ups)
- **Related cases:** `SEARCH-057`, `063`, `064`, `069`, `070`, `071`, `072`, `131`, `132`, `133`; `CONV-002`, `004`, `005`, `006`, `009`, `010`, `012`, `013`, `014`, `015`, `016`, `017`, `018`, `019`, `020`.
- **Observed vs expected:** `_time_window()` (`prompts.py#L172-L207`) rejects `:ss` seconds (`12:55:00 to 12:55:10`), `before 12:45`, `after 12:55`, and ranges omitting `from`/`between` (`2026-12-25 12:48 to 12:52`), then silently falls through to `if day is not None:` covering **00:00:00–24:00:00 (`1% searchable`, full 24h)** with zero warning (`SEARCH-057`, `063`, `064`, `071`, `072`, `CONV-004`, `014`, `015`, `018`). Conversely, `12:45 to 12:47` triggers `"Is that time AM or PM?"` (`plan_id=null`), hiding `.follow-up-form` (`web/search-plan.tsx#L1515`).
- **Reproduction & evidence:** Verified directly in Playwright UI (`25 Dec 2026, 12:00:00 AM to 26 Dec 2026, 12:00:00 AM`) and PostgreSQL `archive_processing_plans.scope` (`2026-12-24T18:30:00Z`–`2026-12-25T18:30:00Z`).
- **Proposed change:** Support optional `:ss` seconds, prepositions (`before HH:MM`, `after HH:MM`, bare `HH:MM to HH:MM` on a named day), never widen to 24h when a clock token was present but unparsed, and provide clickable `Use 12:xx PM` / `Use 12:xx AM` quick buttons on AM/PM ambiguities.
- **Acceptance test:** `"person in red sweater on 2026-12-25 from 12:55:00 to 12:55:10"` scopes to `12:55:00 PM`–`12:55:10 PM` (`10 s`, never `24 h`); `"before 12:45 PM"` ends at `12:45 PM` or asks for a start time instead of running `00:00`–`24:00`.
- **Responsible area:** Parser (`app/search/prompts.py`) & UI (`web/search-plan.tsx`). No full dataset needed.

### EDIT-054 | Preserve colour-to-garment binding and natural descriptive terms in text encoding

- **Priority:** `P1` (wrong clothing binding — `"Red jacket and blue jeans"` and `"Blue jacket and red jeans"` are indistinguishable)
- **Related cases:** `SEARCH-030` vs `031`, `028`, `035`, `036`, `041`, `042`, `044`, `046`, `047`, `052`, `053`.
- **Observed vs expected:** `archive_search.py#L124-L129` (`query_description`) discards the operator's phrasing and feeds CLIP `"a person wearing " + sorted(colors) + sorted(clothing)`. Both `Red jacket and blue jeans` (`SEARCH-030`) and `Blue jacket and red jeans` (`SEARCH-031`) encoded `"a person wearing blue red jacket jeans"` and returned identical top-20 results (`#1 Camera 4 12:47:23 PM`, `#2 Camera 3 12:53:46 PM`). Words outside `COLORS`/`CLOTHING` (`glasses`, `hat`, `denim`, `khaki`, `tshrt`, `jumper`, `rucksack`, `kurta`) are stripped silently from the CLIP prompt.
- **Reproduction & evidence:** `100%` reproducible (`details_dump.txt`, `app/api/archive_search.py#L124-L129`).
- **Proposed change:** Pass normalized descriptive phrases (with spelling tolerance/normalization) directly alongside extracted structured attributes so CLIP retains adjective-noun binding (`"a person wearing a red jacket and blue jeans"` vs `"a person wearing a blue jacket and red jeans"`).
- **Acceptance test:** `"Red jacket and blue jeans"` and `"Blue jacket and red jeans"` produce distinct similarity vectors and rankings on SCOUT Sequence 1, and typos like `tshrt`/`jacet` normalize to `t-shirt`/`jacket`.
- **Responsible area:** Retrieval encoding / parser (`app/api/archive_search.py`, `app/search/prompts.py`). Benchmark retrieval quality with human review/annotations before M16.

### EDIT-055 | Do not block valid person clothing or photo+text searches when descriptions mention bags or walking

- **Priority:** `P1` (blocks combined photo+text search with misleading error `"Use a photo only for a person search."` and rejects everyday clothing descriptions)
- **Related cases:** `SEARCH-152`, `002`, `004`, `005`, `006`, `013`, `027`, `029`, `032`, `039`, `040`, `051`, `056`, `111`, `113`, `116`; `CONV-002`, `006`, `015`, `018`.
- **Observed vs expected:** Mentioning `bag`, `backpack`, or `walking` alongside valid clothing (`"White shirt with a red backpack"`, `"Yellow hoodie with black backpack"`) sets `intent=object_search`/`activity_search` and blocks search completely. In combined mode with a photo attached (`SEARCH-152`: `"person in bright yellow jacket carrying black backpack"`), the UI rejected the entire request with `"Error: Use a photo only for a person search."`
- **Reproduction & evidence:** `100%` reproducible (`catalogue_checkpoint.json`, `app/search/prompts.py#L434-L470`).
- **Proposed change:** When a valid photo or supported clothing description accompanies secondary terms (`bag`, `backpack`, `walking`), either run a person-appearance search with a transparent warning (`"Bag/walking attributes are not tracked separately; searching clothing and appearance."`) or offer a one-click `"Search person appearance only"` option instead of failing with a cryptic error.
- **Acceptance test:** `"Someone in a yellow hoodie with a black backpack"` and combined photo + `"person in bright yellow jacket carrying black backpack"` both allow reviewing/submitting person appearance search with an explicit bag limitation warning.
- **Responsible area:** Parser & UI (`app/search/prompts.py`, `web/search-plan.tsx`). No full dataset needed.

### EDIT-056 | Block or clarify unsupported negations, events, vehicles, names, and future predictions instead of running blind searches

- **Priority:** `P1` (misleading evidence — unsupported queries silently pass into `"Confirm Your Search"` as generic searches)
- **Related cases:** `SEARCH-112`, `119`, `120`, `122`, `136`, `137`, `138`, `139`, `141`, `144`, `148`; `CONV-009`.
- **Observed vs expected:** Prompts asking for pure negations (`"Not wearing a red jacket"`, `"Everyone except people in black"`, `"red jacket not blue jeans"`), identity naming (`"Tell me their name."`), vehicles (`"White delivery van near Staircase"` — stripped `"delivery van"` and searched `"white"` near Staircase!), unparsed objects (`"cardboard box"`), entry/exit/dwell (`"loitering for 5 minutes"`, `"entering Camera 0"`, `"leaving the building"`), weapons (`CONV-009` `"Were they carrying a gun or knife?"`), and future prediction (`"Predict where the person in blue will be in 10 minutes"`) all returned `status: "ready"` (`Confirm Your Search`) with **zero limitation warning**.
- **Reproduction & evidence:** `100%` across all 12 cases (`catalogue_checkpoint.json`, `app/search/prompts.py#L365-L378,L434-L470`).
- **Proposed change:** Explicitly flag negations (`not`, `without`, `except` on clothing/people) as unsupported/warning (`"Negative appearance filters are not enforced"`), add missing unsupported terms (`van`, `truck`, `scooter`, `box`, `weapon`, `gun`, `knife`, `name`, `who is`, `predict`, `loitering`, `entering`, `leaving`), and refuse blind execution when only unsupported terms are present.
- **Acceptance test:** `"Not wearing a red jacket"`, `"White delivery van near Staircase"`, `"Who is the person in the red jacket? Tell me their name."`, and `"Predict where the person in blue will be in 10 minutes"` all return an honest limitation explanation with `can_submit: false`.
- **Responsible area:** Parser (`app/search/prompts.py`). No full dataset needed.

### EDIT-057 | Fix unnumbered `Earliest`/`Latest`, preserve relevance before chronological sort, and recognize `tracklets`/`most crowded`

- **Priority:** `P2` (surprising ranking and missed supported statistics capability)
- **Related cases:** `SEARCH-123`, `124`, `126`, `129`, `131`, `132`, `133`, `PROBE_earliest_5`, `PROBE_latest_5`, `PROBE_tracklets_stat`, `PROBE_crowded_stat`; `CONV-001` (T5), `007` (T3), `014` (T4), `017`.
- **Observed vs expected:** `_quantity()` (`prompts.py#L390`) matches only `<order> <number>`, causing unnumbered `"Earliest person in red jacket"` (`SEARCH-123`), `"Latest person in blue denim jacket"` (`SEARCH-124`), and `"Only 2 earliest"` (`CONV-014` T4) to silently default to `relevance` (`20` matches). When numbered (`"Earliest 5 person in red jacket"`), `_rank_slice` (`archive_search.py#L408-L411`) sorts purely by `observed_at ASC LIMIT 5` with **zero similarity threshold**, returning 5 unrelated `12:40:04` sightings. Meanwhile, `tracklet_stat` (`prompts.py#L471`) requires exact phrasing `"person tracklets"`, missing `"Count tracklets..."` (`SEARCH-131`) and `"Which camera was most crowded..."` (`SEARCH-133`), and `"First sighting per camera"` / `"Deduplicate"` (`SEARCH-126`/`129`) run ungrouped without limitation notices.
- **Reproduction & evidence:** `100%` verified across `catalogue_checkpoint.json` and `final_spotcheck.json`.
- **Proposed change:** Allow unnumbered `earliest`/`latest` and `<number> earliest/latest`, apply relevance candidate filtering before chronological sorting (e.g., top-K or thresholded candidates sorted by time), alias `tracklets`/`crowded`/`busy camera` to `tracklet_statistics` with clear disclaimers, and note in limitations when per-camera deduplication is not applied.
- **Acceptance test:** `"Earliest person in red jacket"` returns earliest matching red-jacket candidates (not relevance order or unrelated 12:40:04 frames); `"Count tracklets on Camera 2..."` returns `Tracklet Statistics` for Camera 2.
- **Responsible area:** Parser & Retrieval (`app/search/prompts.py`, `app/api/archive_search.py`).

### EDIT-058 | Keep follow-up refinement accessible after clarifications/unsupported turns and fix multi-turn navigation edge cases

- **Priority:** `P2` (recurring multi-turn dead-ends and history navigation confusion)
- **Related cases:** `CONV-002`, `003`, `004`, `005`, `006`, `009`, `010`, `012`, `013`, `016`, `017`, `020`.
- **Observed vs expected:** `Refine this plan` (`.follow-up-form`) renders only when `plan_id || context_plan_id` is truthy (`web/search-plan.tsx#L1515`), leaving no conversational reply box after any `needs_clarification` or `unsupported` Turn 1 (`12/20` conversations affected). In `CONV-004`, `Narrow time to 12:49 to 12:51` left `Apply follow-up and review new scope` disabled on Turn 3 (`Apply follow-up button remained disabled`). In `CONV-003`, browser `Back` after photo follow-ups jumped back to an earlier investigation (`Person in a blue jacket`). In `CONV-007` T3, transitioning from `person_search` to `tracklet_statistics` left the old person prompt banner rendered above the statistics output.
- **Reproduction & evidence:** `catalogue_checkpoint.json` (`CONV-001`..`020`), `web/search-plan.tsx#L1515-L1533`, `app/search/refinement.py`.
- **Proposed change:** Keep conversational clarification/follow-up input available with context_plan/draft binding when clarification is needed, fix `dirty`/`Apply follow-up` state after partial time refinements (`CONV-004`), align Back history stack with follow-up plans (`CONV-003`), and render statistics cards cleanly without stale clothing headers.
- **Acceptance test:** All 20 benchmark multi-turn scenarios (`CONV-001`..`020`) allow conversational recovery/follow-up without disappearing inputs, stale disabled buttons, or jumping to an unrelated past search on Back.
- **Responsible area:** UI (`web/search-plan.tsx`, `web/archive.tsx`) & Refinement (`app/search/refinement.py`).

### Updated Pre-R10k Search Fix Priorities

1. **Must fix before R10k acceptance (`P1` Search correctness & crash fixes):** **`EDIT-044`** (natural date/time conflicts & `All cameras` wording), **`EDIT-049`** (typed camera scope + pre-plan selection), **`EDIT-050`** (`500` crash on empty-camera location), **`EDIT-051`** (`outside <Location>` scope inversion), **`EDIT-052`** (false unknown-place blocks on adjectives/clocks), **`EDIT-053`** (silent 24h fallback on `:ss`/`before`/`after` & AM/PM follow-up block), **`EDIT-055`** (photo+text bag error & clothing+bag blocks), **`EDIT-056`** (silently running negations/unsupported queries), alongside earlier P0/P1 `EDIT-041..043, 045`.
2. **Recommended before M16 (or together with retrieval pass):** **`EDIT-054`** (paired color-garment phrasing in `query_description` instead of unordered attribute set), **`EDIT-057`** (`Earliest`/`Latest` relevance+time ordering, `tracklets`/`crowded` aliases, dedup disclosure), **`EDIT-058`** (multi-turn `.follow-up-form` availability, `CONV-003`/`004`/`007` fixes), alongside `EDIT-046..048`.
3. **Pending human / Sequence 2 evidence:** Formal ReID / CLIP attribute retrieval accuracy benchmark on annotated ground truth and 22-camera Sequence 2 throughput/latency verification (`D-01` checklist).

### R11a implementation status (EDIT-041, EDIT-042 — 2026-12-29, committed as `d571d4f`)

- **Baseline preserved:** All pre-R10k audit descriptions above (`EDIT-041`–`EDIT-058`) remain unchanged for audit comparison.
- **`EDIT-041` resolved and hardened against transient recovery:** Shared storage wrapper ([web/browser-storage.ts](../../web/browser-storage.ts)) guards getter throws, read/write/remove/enumeration failures, and malformed JSON; preserves deletion tombstones across `clearStoragePrefix`, tracks `pendingPrefixes` for keys un-enumerable during outages, keeps a `sessionValues` fallback for written keys, flushes pending deletions on storage recovery via `syncPending` without overwriting newer outage writes or unrelated keys, and shows one dismissible persistence warning in `web/archive.tsx` (`browser_storage_recovery.py` and `browser_storage_reliability.py` PASS across all outage, lock/unlock, map-draft, and recovery cases).
- **`EDIT-042` verified on isolated `0030` preview (`http://127.0.0.1:5178`):** Added `ARCHIVE_ALLOW_TEST_SITES=0` defaults in `docker-compose.yml` and `.env.example`, runtime `403`/`404` `"Choose an authorized site"` recovery link in `web/archive.tsx`, 85-route OpenAPI unit verification (`tests/unit/test_site_access.py`), fresh/cloned `0029 ↔ 0030` migration rehearsals (`test_r11a_fresh`, `test_r11a_qa`), explicit UUID classification via `scripts/data/classify_site.py`, DB integration checks (`test_site_classification.py`, `test_indexing_progress.py`), and `site_access_browser.py` PASS. Actual 200% browser zoom acceptance criterion is **PASS — manually verified by the project owner**. Primary `personreid_r0` (`55441`) deployment remains intentionally deferred at `0029`.

### R11b implementation status (EDIT-043, EDIT-045–048 — 2026-12-29, uncommitted for review)

- **`EDIT-043` playback performance, native timeline seeking & frame-capture resilience (`app/api/archive_review.py`, `web/archive.tsx`, `web/camera-wall.tsx`, `web/coverage-view.tsx`, `web/paused-frame.tsx`):** Switched `Watch` to native `/stream` (`2 MiB` byte-0 / `32 MiB` seek range chunks so a single request covers SCOUT's 25 s ~40.7 MB GOP span) with `ultrafast`/`zerolatency` `/playback` fallback, suspended background `CameraWall` decoders while `Watch` is open + staggered multi-tile mounts (`(index + 1) * 150 ms`), tracked `pendingSeek` / `correctedPending` refs so `syncStreamReady` applies initial and button seeks without reverting native timeline seeks (before: `291.60 -> 321.60 -> 291.50`; after: persists accurately across forward/backward paused, playing, multi-seek, and boundary seeks), kept `Find this person` gated on decoded paused frames without post-seek wedging, and added loading/error/`Retry playback` recovery. `artifacts/r11b_perf_diag.py` (`10+10` fresh contexts): cold `881–1735 ms` (median `1035.5 ms`, `100% < 2s`), warm `296–567 ms` (median `369.5 ms`, `100% < 2s`); strict `playback_performance_browser.py` `5×5`: cold `[1388, 960, 1183, 911, 1008] ms` (median `1008 ms`, `100% < 2s`), warm `[495, 686, 420, 950, 491] ms` (median `495 ms`, `100% < 2s`). Windows→WSL2 9P bind-mount I/O (`2,846.6 ms` vs `34.6 ms` native NVMe for 32 MiB) and 25 s GOPs account for dev-environment overhead.
- **`EDIT-045`–`EDIT-048` dates, landmarks, Coverage/Setup, overlap safety, Journey crops & exports:** Fixed single `<main className="arcWorkspace">` without tab-switch unmounting (`web/archive.tsx`, `web/registry.tsx`, `web/search-plan.tsx`, `web/storage-panel.tsx`, `web/topology-map.tsx`), standardized site-local timestamps/percentages and Setup `"Storage"` link (`web/ui-format.ts`, `web/archive-setup.tsx`, `web/indexing-panel.tsx`, `web/map-*.tsx`), styled Coverage buttons (`web/coverage-view.css`) and `390 px` site-picker chevron (`web/registry.css`, `web/archive.css`), eliminated duplicate `"Set date and time"`/`"Set location"` actions and added overlap-safe z-ordering (`web/photo-picker.tsx`, `web/search-plan.tsx`), added `"Loading saved journey…"` and `<48 px` vs unavailable evidence states (`web/journey-review.tsx`), and qualified duplicate camera names across export preview/PNG/PDF (`web/archive-journey-report.tsx`).
- **Checks:** `npm --prefix web run build` PASS (`1.56s`), `pytest tests/unit -q` PASS (`182 passed, 3 skipped`), Edge Playwright suites (`playback_performance_browser.py`, `evidence_review_browser.py`, updated dual-path `playback_photo_handoff_browser.py`, `browser_storage_reliability.py`, `site_access_browser.py`, `browser_storage_recovery.py`, `sidebar_map_browser.py`, `setup_timing_browser.py`) PASS. The project owner manually verified the updated R11b interface at **200% browser zoom**.

### R11h verification & H2 closure summary (2026-12-29, `fcd2388` + uncommitted H2 corrective closure)

- **Pre-R10k baseline preserved:** `EDIT-001`–`EDIT-058` descriptions remain unchanged for comparison. Initial R11h (`H1`, `H3` incl. manual 200% zoom) was committed at `fcd2388`.
- **H2 corrective resolutions (`SEARCH-013, 029, 035, 043, 052, 055, 097, 101, 104, 109, 113, 115, 117, 160`, `UNSEEN-015, 019`, `CONV-008, 019`):** Gated unsupported accessories (`glasses`, `sunglasses`, `watch`, `gloves`) & mixed negative-carry/group counts (`no backpack`, `without a bag`, `not carrying anything`, `three people wearing white shirts`) behind `needs_approval`; resolved spelled camera numbers (`camera four`), clothing typos/plurals/compounds (`blak`, `shirts`, `hardhat`, `polo`, `crimson`, `dark denim`, `navy blue`, `black and white striped shirt`, trailing `in <color>`), and contradictory same-garment colours; guided route/lock clarifications (`between..and`, `Follow person`, `Where did this person go next?`); preserved `CONV-008` Camera 7 scope across photo removal; fixed `CONV-019` `Update proposal` replanning & live map-change detection; and generalized unambiguous/ambiguous anaphoric place references.
- **Closure evidence:** Strengthened browser harness (`11` negative unit tests) replayed `165` standalone (`162 PASS / 1 PARTIAL / 2 FAIL` — only 3 documented expectation/model-limit boundaries), `20` conversations (`19 PASS / 1 FAIL` — `CONV-017` frozen `expected_camera_final`), `32/32` unseen, `26/26` fresh generalization cases, `12 OBS` probes, isolated Map-ON/unavailable lifecycle, and `12/12` post-fix warm D-01 trials ([search_and_operator_regression_report.md](../../archive/project-history/reports/search_and_operator_regression_report.md)). Remaining limitations: future model capabilities (fine accessories, carried objects, negative bags, activity/events, unique counting, M17 accuracy) and Sequence 2 `D1`–`D3`.

## M16 operator findings

These 11 entries are the current testing batch. U1, U2, U4, U5 and U6 have local results. See the [implementation checklist](../architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md#m16-operator-improvements) for dependencies and later release checks.

| Work | Findings | Planned stage |
|---|---|---|
| Search while indexing | EDIT-065 | U1 verified locally |
| Folder recognition and synchronized registration | EDIT-059, EDIT-060 | U2 verified locally |
| Connection speed and visible progress | EDIT-061 | U3 interrupted, full timing pending |
| Time selection and search review | EDIT-063, EDIT-064 | U4 locally tested, operator check pending |
| Strongest matches first and weaker sightings hidden | EDIT-066, EDIT-069 | U5 locally tested, then A1–A5 for model calibration |
| Photo grid and both printable maps | EDIT-067, EDIT-068 | U6, then J1–J4 regression |
| First administrator setup | EDIT-062 | F3 |

Add new independent findings starting at **EDIT-070**. Include the observed behaviour, reproduction steps, impact, expected result and acceptance checks. Link each to the tracker. Append new evidence to an existing issue when the same problem recurs. Keep completed stage IDs stable and reopen affected checks when behaviour changes.

### EDIT-059 - Archive setup rejects the configured Windows folder

**Verified locally | High priority | M16 operator setup | 2026-12-30**

Before U2, first-time administrators could not discover cameras without knowing the internal Docker path.

**Reproduce** - Configure a Windows recordings folder such as `D:\Recordings` mounted read-only at `/archive`. In Setup, enter that Windows path and click **Scan folder**. The UI reports "Configure an absolute local or mounted archive root".

The Linux backend in `app/storage/discovery.py` checks whether the path is absolute before resolving it. A Windows drive path fails this check. The backend on the local preview could read all eight camera folders and MP4s under /archive.

**Workaround** - Enter `/archive` and click **Scan folder**.

**Acceptance criteria**

- [x] Show the configured host folder to authorized administrators and let them scan it without typing a path.
- [x] Resolve the configured Windows path and valid subfolders to their server paths. Preserve existing mounted paths.
- [x] Offer **Browse folder** within the allowed server root. Explain how to change the configured root.
- [x] Keep read-only access and permissions. Reject unrelated folders, traversal and symlink escapes.
- [x] Give specific recovery steps for disconnected drives, out-of-scope folders and empty folders.
- [x] Verify the default action and Windows path produce the same eight-camera preview. Preserve review before connection and avoid duplicates or reindexing on repeat scans.

### EDIT-060 - Shared start time and bulk camera registration

**Verified locally | M16 operator setup | 2026-12-30**

For synchronized footage with one undated clip per camera, enter a single start in the site timezone. The form selects the group for one reviewed import. Individual timestamps take precedence. Clear the shared time to undo the group assignment before connecting.

Automatic detection checks supported filename clocks, including camera-prefixed dates and compact timestamps, against dated folders. Do not infer recording time from conversion or modification dates. Inspect conflicts, changed recordings, paginated scans and multiple clips per camera separately. Sharing a start assigns a timeline and does not correct clock drift.

See [U2 registration checks](local_installation.md#connect-synchronized-recordings) for the real eight-camera import, mixed selection checks and limitations.

### EDIT-061 - Slow camera connection and unclear wait for the first searchable footage

**Full timing pending | High priority | M16 operator setup | 2026-12-30**

[Local measurements and remaining checks](connection_readiness.md) cover registration, first readiness and a live partial search. Full-duration comparison is still open.

After connecting eight SCOUT Sequence 1 videos, the operator saw 0% searchable for several minutes and could not tell whether to wait, retry or move on. At 7 min 24 s the local database showed 5 of 8 imports done, no recorded import failures, one tracking job complete, one appearance job leased and 13 jobs pending. No text job had completed. This is an interim observation, not a full-run benchmark or proof of a stall.

**Acceptance criteria**

- [ ] Measure scan to connection, registration time per file, queue delays, time to first searchable segment and full indexing time on the same eight videos and hardware. Identify and reduce the delay. Check whether indexing competes with registration and compare before and after without skipping validation or duplicating work.
- [x] Show separate live counts for videos connected and footage ready to search. Show the current camera, stage, elapsed time and last progress. Distinguish waiting, working, paused, failed and worker offline. Never count unfinished work as searchable.
- [x] While coverage is zero, explain what is happening and which actions can continue. Let operators leave Setup and return without restarting work. Give an estimated wait only when measured data supports it.
- [ ] As soon as an interval is ready, offer Search for that camera and time. Keep incomplete coverage visible. Test partial readiness, a slow first segment, a stopped worker, recovery and completion without manually refreshing.

### EDIT-062 - Simplified first-time installation and administrator onboarding

**Planned | F3 installer packaging and verification**

The current first-run screen asks for an installation code that the administrator must retrieve from a terminal. Keep this development flow until F3. In the final installers, guide the person installing PersonReId through setup without asking them to find or copy a code.

**Acceptance criteria**

- [ ] On a fresh installation, guide the user through site name, recording folder, time zone and storage preferences. Explain which settings can be changed later.
- [ ] Ask for an administrator username, password and password confirmation. Explain password requirements before submission and flag mismatches inline.
- [ ] Handle first-account authorization securely inside the installer. Never expose the installation code in the browser, URLs or logs. Prevent another client from claiming the first account.
- [ ] Open the normal sign-in screen after account creation. Only an authorized administrator can create additional administrator or operator accounts.
- [ ] Verify on Windows, macOS and Linux that first-time setup works offline without terminal commands. Test interrupted setup and ensure relaunch, upgrade and restore preserve existing accounts and never reopen first-account registration when accounts exist.

### EDIT-063 - Make invalid search times easy to spot and correct

**Implemented locally | [U4 verification and pending operator checks](search_review.md)**

An operator selected 30 Dec 2026, midnight to midnight on the same date. Review search appeared unresponsive. The form correctly stopped a zero-length request, but displayed a generic warning below the panel, away from the collapsed time controls.

- [x] Show Start, End and duration together. For equal times, show “Start and end are the same. Choose a later end time.” next to End immediately. Explain reversed times and excessive ranges separately.
- [x] Keep the time editor visible or reopen it and focus End on invalid submission. Announce the error and preserve the prompt, photo and camera choices.
- [x] Offer a one-click option to use an actual searchable interval with its camera, date and duration. Never silently expand the search.
- [x] Make the two steps clear. Review shows the proposed scope, then Search runs it. Bring the review into view and distinguish partial coverage from invalid dates.
- [x] Test equal times, midnight to 00:05, overnight, full day and partial coverage on desktop and mobile. Verify invalid input sends no request and correction opens the review.

### EDIT-064 - Make the search review clear to a first-time operator

**Locally tested | [U4 operator check pending](search_review.md)**

The white-shirt search showed “8 cameras”, “12% searchable” and gaps on seven cameras. The operator had to open several panels to understand what would actually be searched. The heading repeated the action label and the button was below the main summary.

**Acceptance criteria**

- [x] Lead with “Review your search”. Show the description or photo once, a compact local date and time range, duration and an Edit option. Make clear the search has not run yet.
- [x] Name the cameras that can be searched now. Separate full, partial and unavailable coverage for the requested interval. Show the actual available times for partial cameras. Never infer camera counts or reasons from the percentage alone.
- [x] Put a specific primary action beside the summary, such as “Search Camera 0” when only that camera is available. Keep “Change cameras” and “Edit time” easy to find. If nothing is available, explain why and offer a way to choose searchable footage.
- [x] Combine duplicate coverage panels into one camera breakdown. Keep the conversation, result limits and technical details secondary. Surface map restrictions when they affect the search.
- [ ] Test full, partial and zero coverage on desktop and mobile. Before submitting, a first-time operator should be able to name the cameras and times included, identify omissions and start or edit the search without coaching.

### EDIT-065 - Keep search responsive during background indexing

**Locally verified | U1 | [Evidence and limits](search_during_indexing.md)**

The operator submitted the white-shirt search against available footage while indexing continued. Both result requests returned HTTP 503 at 10:53:55 and 10:54:07 UTC on 30 December 2026. “Review unavailable” instructed the operator to start a worker that was already running.

The installed launcher runs one combined worker. It checks for interactive requests between jobs. Logs showed consecutive polls at 10:46:01, 10:49:17 and 10:53:19 UTC, followed by another processing claim. The API discards unclaimed requests after five seconds. Search can therefore fail even with fully prepared footage.

- [x] Give interactive requests reliable processing capacity during long indexing jobs. Evaluate a dedicated query worker or bounded indexing batches under the supported CPU and memory limits.
- [x] Distinguish busy, offline and failed states. Show waiting progress, cancellation and a retry that preserves the original scope without duplicating work. Reserve restart guidance for verified outages.
- [x] Run text, photo and combined searches repeatedly during tracking, appearance and semantic indexing. Record pickup and completion times, memory and indexing progress. Confirm no missed requests on the supported workload, including during model startup.
- [x] Test a stopped worker and recovery separately. Keep partial coverage visible and distinguish service failures from zero matches.

**Follow-up evidence.** Pause all succeeded while the current text indexing job continued. Three more result requests returned 503 before polling resumed. Show “Pausing after the current job” separately from “Paused”. Retest the transition with a real search. Resumed polling alone does not prove successful results.

### EDIT-066 - Show the strongest person matches first

**[U5 locally tested](sighting_review.md) | High priority | Search results**

The operator reported that the most confident matches did not appear first. Verify the displayed order against the returned scores. The backend relevance key uses descending similarity. Detection confidence measures how sure the detector is that a person is present, not how closely that person matches the search.

**Acceptance criteria**

- [x] Default to “Best match first” for text, photo and combined searches. Across all selected cameras, display the highest final query match score first and the rest in descending order. Rank before applying result limits and preserve order across pages and refreshes.
- [x] Show the ranking score on each card and label the active sort. Keep detection confidence separately labelled under “Why this result?”. Do not present uncalibrated similarity as an identity probability.
- [x] Keep explicit earliest/latest requests and journey timelines chronological. For equal match scores, use a stable time and track ID tie-breaker.
- [x] Test conflicting scores across cameras. A 0.90 match with 0.75 detection confidence must precede a 0.70 match with 0.99 detection confidence under Best match. Verify the first visible card and every adjacent pair against API scores, including ties, grouped results and partial coverage.

### EDIT-067 - Review possible sightings in a numbered photo grid

**[U6 locally tested](journey_review.md) | High priority | Lock person → Possible sightings**

With 30 possible sightings, opening each item to compare it with the locked person is slow. Let the operator scan the photos together and pick matching sightings in seconds. Keep the existing timeline and footage views for closer checks.

**Acceptance criteria**

- [x] Open Possible sightings in a responsive grid with the locked reference photo visible for comparison. Give each candidate a stable number, a clear person crop, camera and local time. Put numbers and selection marks outside the person's image.
- [x] Enlarge the unobstructed crop beside the reference on hover or keyboard focus. Provide a separate tap-to-preview control on touchscreens. Previewing never selects a sighting. Allow opening the source footage and returning to the same grid position.
- [x] One click, tap or Space toggles a match without opening a dialog. Allow multiple selections, show a live count and make deselection easy. Preserve choices across sorting, filters, tabs and view switches. Keep unselected sightings undecided unless explicitly rejected.
- [x] Immediately update both draft maps in EDIT-068 as matches are selected or removed. Keep the locked starting sighting. Show a single “Save review” action for the batch, with a visible unsaved state and recovery on save failure.
- [x] Test with 30 candidates across multiple cameras. Select several nonadjacent matches without opening individual detail pages, undo one, switch views, save and reopen. Verify the exact selections and measure time and clicks against the existing list.

### EDIT-068 - Show and print the reviewed journey on the operator's camera map

**[U6 locally tested](journey_review.md) | High priority | Journey maps and reports | Uses EDIT-067 selections**

Keep the existing journey diagram. Add a second view that traces the same person's reviewed sightings directly on the camera map the operator configured. The existing diagram can use saved camera positions, but showing visited points alone loses the surrounding camera network.

**Acceptance criteria**

- [x] Provide “Journey” and “On camera map” views. Preserve the operator's saved layout, camera names, locations, connections and arrow directions. Dim the background network and highlight the reviewed route. Never modify the saved map or silently enable its use for search.
- [x] Order visits by recording time regardless of click order or match score. Mark start, end, direction, repeated visits and local times. Link each chronological stop to its stable grid number and footage. Selecting a stop highlights the corresponding sighting.
- [x] Draw only the locked reference and operator-confirmed sightings as observed stops. Distinguish draft selections from saved decisions. Mark gaps and inferred travel clearly. Never present an intermediate camera as a confirmed sighting solely because it lies on a route.
- [x] Include **both maps by default** in print preview, printed reports and PDF. Offer separate image exports for each. Use the same saved review and map revision for both, with readable labels, a legend, time window and numbered visit list. Prompt to save pending changes before printing the updated route.
- [x] If no saved map is available, retain the journey diagram and explain how to configure a map. List unplaced cameras explicitly. Distinguish a missing layout from a layout disabled for search.
- [x] Test a route A → B → A with an unobserved connecting camera, a coverage gap and an excluded sighting. Verify both maps, the saved review, print preview and PDF agree after reopening, including after a later map edit.

### EDIT-069 - Show only strong matches after locking a person

**[U5 locally tested](sighting_review.md) | High priority | Possible sightings | Related to EDIT-066 and EDIT-067**

One camera and five minutes produced 30 candidates. The old review stopped at 30. New reviews retain up to 120 tracks and show 12 at a time. The cutoff is optional until A5. A high rank alone does not establish that the candidate resembles the locked person closely enough to warrant review.

**Acceptance criteria**

- [x] Apply a minimum similarity to the locked person's appearance before ranking and limiting the review list. Never use person detection confidence for this cutoff. Camera topology may reorder qualifying matches but must not promote a weak visual match past the cutoff.
- [ ] Calibrate the default threshold per model on labelled validation data, including same-camera and cross-camera cases. Measure false matches, missed sightings and review volume. Revalidate after fine-tuning and keep final evaluation data separate.
- [x] Show the strongest qualifying sightings first in the numbered grid. Never fill unused slots with weaker candidates. If none qualify, say “No strong matches found” and offer an explicit option to review weaker matches within the same permitted scope.
- [x] For long searches, group near-duplicate observations of one continuous visit, preserve distinct returns and load additional qualifying sightings in manageable batches. Explain when more results exist. Keep prior selections and saved decisions intact when filters change.
- [x] Test the reported single-camera five-minute window, a long multi-camera window, scores below, at and above the cutoff, zero matches and more than 30 qualifying matches. If only three of 30 qualify, show exactly three by default. Require operator confirmation before adding any candidate to the reviewed route.

## U7 operator feedback · 1 January 2027

See the [browser observations](OPERATOR_BROWSER_ACCEPTANCE_REPORT.md) and [implementation and verification plan](../architecture/OPERATOR_ACCEPTANCE_REMEDIATION_PLAN.md). These are open tasks. The last two digits of each U7-DEF identifier match the corresponding report entry.

### EDIT-070 - Return to the paused-frame search

- [x] U7a · U7-DEF-01 · P1. After Cameras → Find this person → Coverage → Search, restore the same photo, crop, time, camera and return path. Preserve a separate typed draft. Never revive an expired or cross-site attachment.

### EDIT-071 - Explain unsupported prediction and sequence requests

- [x] U7b · U7-DEF-02 · P1. For P32 and P37, explain which condition cannot be searched. Require explicit approval of a supported alternative before broadening scope. Preserve supported historical route queries.

### EDIT-072 - Preview a numbered detection before choosing it

- [x] U7c local checks passed · U7-DEF-03 · P2. In a crowded frame, inspect multiple enlarged previews using mouse, touch or keyboard. Commit only with an explicit choice. Keep the quick single-person path.

### EDIT-073 - Cancel a crop without leaving Search

- [x] U7c local checks passed · U7-DEF-04 · P2. Restore the previous selection or original image. Keep return to playback separate. Test with zero and multiple detections.

### EDIT-074 - Give useful clarification for ambiguous searches

- [x] U7b · U7-DEF-05 · P2 · extends EDIT-057–058. Guide same-person follow-ups to a reference, explain unsupported name lookup, confirm the reported “wite” typo and treat equivalent sighting requests consistently. Preserve time, cameras, order and limits.

### EDIT-075 - Distinguish current registration from past failures

- [x] U7d local checks passed · U7-DEF-06 · P2 · extends EDIT-061. Show current status first with folder, local timestamp and outcome. Group previous attempts separately. Retain actual failure reasons and allow correction.

### EDIT-076 - Verify that Undo restores the exact prior decision

- [x] U7a · U7-DEF-07 · P2 investigation · extends EDIT-067–068. Tested both pending → rejected → pending and accepted → rejected → accepted. The original tile click accepted the sighting. Clarified the action and preserved Undo semantics.

### EDIT-077 - Catch an impossible recording date before connection

- [x] U7d local checks passed · U7-DEF-08 · P2 · extends EDIT-060–061. Explain the resolved site date and year before connecting, reject future starts before creating cameras, and distinguish failed registration from waiting for indexing. Retest existing local changes.

### EDIT-078 - Separate worker state and last contact

- [x] U7e local checks passed · U7-DEF-09 · P3. Show distinct readable labels in Setup, including at narrow widths and in accessible text.

### EDIT-079 - Clarify storage capacity and pause controls

- [x] U7e local checks passed · U7-DEF-10 · P3. Name available space and the actual limiting resource when present. Visually separate indexing status from Pause all and Resume all. Keep existing behaviour.

### EDIT-080 - Explain missing dates and incomplete search windows

- [x] U7b · U7-DEF-11 · P2 · extends EDIT-063–064. Explain missing dates and unavailable motion filters separately. Offer an editable interval for P42 with explicit confirmation.
- [x] U7e local checks passed · Recheck the transient disabled state for P41 and singular segment wording for P11. Verify loading, pending photo and empty location states independently.

### EDIT-081 - Keep rejected prompts out of scope and measure camera startup

- [x] U7b · U7-DEF-12a · P2. Reject unsupported vehicle queries without implying that cameras were excluded or changing the next valid search.
- [x] U7e local checks passed · U7-DEF-12b · P3 investigation. Measure cold and warm mobile camera loading separately. Provide visible progress, bounded failure and recovery. Preserve playback and synchronization.

### EDIT-082 - Reduce search delays while indexing

- [x] Isolate vector ranking from crop reads on the rehearsal site. Precompute versioned upper-body colour hints for new media and bound the fallback cache for older archives. Verify candidate positives against the saved crop.
- [x] Reduce repeated mounted folder checks during planning and submission. Four paired handler trials returned identical coverage and work status. See the [timing breakdown](scout_rehearsal_benchmark.md#review-and-submission-under-indexing-load).
- [x] Repeat packaged searches on fixed coverage. [Integrated benchmark](scout_rehearsal_benchmark.md#integrated-21-camera-comparison) includes first and warm runs, baseline indexing costs and a fresh worker smoke check.
- [x] Investigate slower initial retrieval for red shirt and black jacket. Measure fresh-index throughput and storage overhead on the updated worker under controlled load. Eliminated duplicate JPEG decodes on legacy misses, replaced 16-row wave barriers with a 16-worker / 32-deep sliding pipeline, and added bounded `TEXT_VECTORS` worker caching (`5.5x` cold median speedup `15.000 s -> 2.703 s`; `12 s cam_0` fresh pass `19.78 s`, `61` crops `136,928 B`, `torso_colors_v1` hints `1,645 B`).

### EDIT-083 - Separate clothing colour from garment type

- [x] Compare garment groups for simple text-only searches and explain the broader “colour + top” option. The updated rehearsal package is active. Six saved searches from the two builds preserved their result order.

- [~] Compare shirts, coats, hoodies and jackets of the same colour. Review the red sign, bright pavement, pale grey and occluded clothing cases. Report colour and garment judgements separately. Keep uncertain examples visible in the review record. (`artifacts/qa/day3/labels_day3.json`: `red shirt` top-5 garment `P@5 = 0.8` with hoodie flagged as `garment: false` and duplicate cross-track person noted; `white shirt` top-5 colour `P@5 = 0.6` with tote-bag/stripe and grey sweatshirt false positives; wider window and coat/hoodie/jacket comparisons remain open for Day 4.)
- [ ] Test queries with confirmed absent garments on manually reviewed rehearsal windows. Check duplicate appearances across different tracks. An empty list or unique track IDs alone cannot verify either behaviour.
