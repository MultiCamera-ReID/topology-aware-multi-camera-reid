# Project V2 product revision log

See the [revised implementation plan](../architecture/V2_REVISED_IMPLEMENTATION_PLAN.md) for proposed sequencing, dependencies and completion checks for EDIT-001 through EDIT-011.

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

The existing Sequence 1 pilot split in [scout_pilot.md](../planning/scout_pilot.md) and [clipreid_finetuning.md](clipreid_finetuning.md) is a starting point, not yet a verified 25-camera split. Its current training, validation, test and faculty windows use cameras 0–7. The local copy at `C:\Users\fayas\SCOUT_local` has a partial Sequence 2 extraction. Do not assume it contains all cameras or a complete Sequence 2 showcase.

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

## Recommended implementation order

1. Apply the branding and navigation change. Establish the shared camera, location and recording-time model in installation and Setup.
2. Build synchronized preview and structured search controls using the same camera IDs and site clock. Preserve Coverage and History throughout.
3. Repair evidence access, verify scheduled ingestion and enforce indexed-only search before starting the camera map.
4. Build the manual Camera map editor and versioned layouts. Make it usable with zero indexed footage.
5. Add person locking, expanded investigation, journey review and export on the manual map. Clarify storage and retention before retaining new evidence.
6. Add retention and capacity controls, prepare the offline showcase and qualify continuous indexing separately.
7. Add optional map generation, measure its reliability and storage cost, then enable incremental draft updates. Manual operation should remain usable independently.

Use Sequence 1 development footage for iteration under EDIT-001. Keep the held-out test period separate. Demonstrate the revised workflow with all verified Sequence 2 cameras. The existing inventory lists 22 Sequence 2 camera folders, so confirm actual coverage before advertising 25 cameras.

## To clarify

Add new items below as the product review continues. Use `Proposed` until the user agrees. Once agreed, move the point into **Agreed decisions**, assign the next `EDIT-NNN` ID and state what evidence or implementation will make it complete.

| Topic | Question or proposed change | Status |
|---|---|---|
| Synchronized preview | Start at the first covered instant of the selected day and show gaps on a shared clock. Measure the practical number of simultaneous previews. | Proposed default |
| Automatic map updates | Refresh the editable draft automatically and publish after operator review. | Proposed default |
| Journey retention | Decide whether locks survive browser restarts and how long reviewed journeys and supporting images should remain available. | Open |
| Export | Start with PNG and PDF. Decide whether structured exports and optional images are needed. | Proposed default |

## Change history

| ID | Decision | Date |
|---|---|---|
| EDIT-001 | Use Sequence 1 for model development and held-out testing, and Sequence 2 as the separate multi-camera showcase set, subject to full-data and timestamp verification. | 2026-12-26 |
| EDIT-002 to EDIT-006 | Record branding, archive installation, camera administration, synchronized previews and the decision to preserve Coverage and History. | 2026-12-26 |
| EDIT-007 to EDIT-011 | Record structured search controls, visual map editing, optional graph generation and updates, clearer storage management and exportable person journeys. | 2026-12-26 |
