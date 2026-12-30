# M10 English conversational search refinement

M10 focuses on English prompts and conversation context. Multilingual prompt
translation is outside the requested project scope. Every follow-up still
passes the deterministic M6 validator and uses the site's configured registry,
time zone, topology and on-demand planner.

## Follow-up behavior

`POST /v2/sites/{site}/search-plans/{plan}/follow-up` refines a saved prompt
plan and creates a new expiring review plan. It never starts processing by
itself. Time and camera scope carry forward when the follow-up leaves them
unchanged. Explicit time expressions replace the old range. Registered
locations replace the current camera set; `also`, `add`, or `include` adds
location cameras to it, and exclusions remove matching cameras. Appearance
terms can be added, removed with `not` or `without`, or replaced with phrases
such as `change to a blue shirt instead`. Sort order and result quantity can be
changed; `show five more` increases the previous limit, capped at 100.

Vague time changes such as `move it earlier` ask for a concrete range instead
of silently leaving the old time unchanged. Unknown locations, empty camera
sets and unsupported capabilities return a clarification or limitation.

## Conversation history

Migration `0012_conversation_turns` adds an append-only JSON turn list to each
prompt plan and backfills existing prompt plans. A successful refinement
creates a new plan carrying the full history. A clarification is recorded on
the current context plan so the user can correct it and continue. Scope edits
copy the history to their replacement plan. The `/investigate` screen shows
the turns and leaves the follow-up field available after a clarification.

Old plans and search requests remain intact. The new plan is what the operator
reviews and submits, so scope changes do not silently restart or broaden a
search.

## Verification and limits

Unit coverage checks time and camera inheritance, explicit time replacement,
location add/replace/exclude, appearance add/remove/replace, sorting, quantity
increase and vague-time clarification. Database-backed live checks verify
turn persistence, clarification correction and a newly created plan. The
project supports English prompt parsing only; it does not translate prompts.
