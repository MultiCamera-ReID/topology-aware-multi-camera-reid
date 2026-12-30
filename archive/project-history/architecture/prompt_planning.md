# M6 prompt planning and review

M6 turns a supported archive prompt into a conservative, reviewable plan. It
does not run the person detector, create embeddings, queue workers or claim to
have found a person. Search execution and results belong to M7.

## What the user can do

Open `/investigate`, select a registered site, and enter a prompt. The planner
shows parsed appearance terms, the local time window, registered locations,
topology expansion, camera scope, known archive coverage, warnings, and any
clarification or unsupported capability. Person plans can be edited to select
cameras and adjust the time interval. Saving a changed scope creates a new,
expiring M5 plan; the earlier plan is retained for audit and naturally expires.
No video is uploaded.

Coverage prompts such as “Which cameras were offline yesterday?” inspect the
registered archive catalogue and return coverage rows without scheduling model
work. This reports catalogue coverage, not whether a physical camera was truly
powered or recording at that time.

## API

- `POST /v2/sites/{site}/search-plans` with `{ "prompt": "..." }` parses the
  request. A supported person prompt returns an expiring M5 work plan and
  coverage estimate. Clarification and unsupported results create no plan.
- `GET /v2/sites/{site}/search-plans/{plan}` returns the saved prompt, scope,
  parsed interpretation, topology revision, and expiry.
- `POST /v2/sites/{site}/search-plans/{plan}/scope` accepts explicit camera IDs
  and aware start/end timestamps, then creates a replacement review plan.

The plan row stores the original prompt, structured interpretation, and
topology revision alongside M5 scope. The prompt parser is deterministic and
does not send video or prompt text to an external model. Model fingerprints are
attached to the prospective M5 stages so later work can safely reuse cached
features by version.

## Supported first pass

- Person searches with common color and clothing terms.
- Registered location names, their child locations, location exclusions, and
  one-hop topology expansion for “near/around/by” requests.
- `today`, `yesterday`, “past/last N minutes, hours, days, weeks”, “last week”,
  ISO calendar dates, and exact same-day clock ranges with AM/PM or 24-hour
  notation. Relative dates use the site's configured IANA timezone.
- Earliest/latest ordering and a bounded requested result count (stored for
  M7, not yet executed).
- Archive coverage intent.

The parser asks when a clock is ambiguous, a place does not match the site's
registered names, or time scope is missing. It reports object, activity,
reference-image and vague event requests as unsupported or needing clarification
rather than claiming these capabilities. Searchable location aliases, freeform
semantic descriptions, multilingual prompts, reference images, object/event
models, and actual result ranking are future work. English conversational
follow-up is delivered in M10.

## Topology meaning in M6

The site topology is a persistent, versioned configuration from M4. For a
prompt that names a place with a proximity relation, M6 includes cameras
covering the named location and cameras joined by configured topology edges.
The interpretation records the topology revision and warns when the expansion
uses high-uncertainty links. This allows on-demand processing to include likely
adjacent views without indexing the entire archive. M6 does not infer routes,
apply travel-time transition windows, link person tracks, or prove movement;
those are M7/M8 responsibilities. “Near” currently means one graph hop, which
is intentionally visible in the review screen.

## Verification and limits

Unit tests use a fixed clock and synthetic registry/topology fixtures to cover
time zones, ambiguity, location resolution, topology scope, exclusions,
unsupported objects, quantity/order parsing, and coverage intent. Frontend
production build checks TypeScript and bundles the new route. Database-backed
API verification uses the disposable M5 preview database after migration 0011.

The current language is a carefully scoped first pass, not a general natural
language model. Time ranges longer than M5's 31-day limit are rejected during
plan validation. Site aliases and more advanced temporal expressions should be
added as explicit validated parser features with tests before release.
