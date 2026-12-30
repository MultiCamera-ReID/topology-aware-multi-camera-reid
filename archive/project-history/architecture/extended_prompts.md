# M9 extended prompts and archive statistics

M9 introduces a strict capability contract for extended prompt families. The
planner continues to parse deterministically and never schedules inference for
a capability that is not installed and validated.

`GET /v2/sites/{site}/search-plans/capabilities` returns this site's supported
and unavailable prompt families, with the evidence or missing model stated for
each. The search screen shows this list before a prompt is submitted. M9 is
complete for this development installation: supported statistics are usable,
and model-dependent requests are explicitly gated. This does not claim object,
activity, or event model validation that the available data cannot establish.

## Supported statistic

The first statistics operation is **observed person tracklets by camera**. A
request such as `How many person tracklets were observed yesterday?` reads
completed tracking output for the reviewed time and camera scope and returns
per-camera and total counts, processed tracking-segment counts, and archive
coverage. It runs no model work. If the period has no completed tracking
segments, it returns `insufficient_index`; it does not present missing data as
zero people.

These values count camera-local tracklets, not unique people, entries,
occupancy, or activity. The same person can produce multiple tracklets or be
counted by several cameras. Coverage gaps and unindexed intervals are included
so operators can see why the observed count may be incomplete.

The planner also accepts `Which camera had the most person tracklets
yesterday?` and returns the highest observed camera-local tracklet count. Ties
are listed together. The UI sorts the per-camera table by count for this form
of question. It reports which camera had the most indexed tracklets, not which
entrance was busiest or how many distinct people entered.

Object, activity, event, and unique-person count requests now receive distinct
intent labels (`object_search`, `activity_search`, `event_search`, and
`unique_person_count`) so the review screen states what the prompt asked for
when it explains the limitation.

## Explicit capability boundaries

- Object prompts (for example, a person carrying a bag) are rejected because
  this installation has no validated object detector or object tracking stage.
- Activity prompts (for example, someone running or falling) are rejected
  because person appearance embeddings do not establish temporal actions.
- Event prompts (for example, an abandoned package or busiest entrance) are
  rejected because no validated persistence, occupancy, or entry-line model is
  configured.
- Generic unique-person counts are rejected because current camera-local
  tracklets cannot be safely deduplicated into people.
- Vague requests continue to ask for observable criteria rather than inventing
  intent.

This is the supported M9 development scope. Enabling object, activity, or event
search requires a separately selected model, labelled SCOUT examples, measured
precision/recall, and supporting clips in results. M9 must not claim those
capabilities based only on prompt parsing or a text-image score.

## Verification

`tests/unit/test_prompt_planning.py` labels representative tracklet-statistic,
object, activity, event, and generic people-count prompts. The first live
SCOUT sequence 1 request returned 352 observed tracklets across eight completed
camera tracking segments for the one-minute indexed window. The requested
calendar day had 86,340 missing seconds per camera; this is a sparse archive
sample, not a daily people count. The leader prompt named SCOUT Camera 0 with
94 observed tracklets in that sample.

The live API route is `POST /v2/sites/{site}/search-plans`. No migration is
needed: M9 reads existing track, work, recording, and coverage tables.
