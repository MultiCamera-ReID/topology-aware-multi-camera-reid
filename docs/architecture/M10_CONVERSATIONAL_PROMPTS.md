# M10 conversational and multilingual prompts

M10 adds an offline phrase-mapping subset for English, Malayalam, Manglish,
and Hindi, plus plan-scoped conversational refinement. It is deliberately not
a general translator or an unconstrained language model. Every normalized
prompt still goes through the M6 deterministic validator and the same site
registry and time-zone checks.

## Multilingual subset

The supported lexicon covers common search terms for a person, red clothing,
nearby registered places, today/yesterday, and the `past 24 hours` range. Site
location names should be entered exactly as they appear in Camera registry.
Unknown phrases remain visible in `normalized_prompt` and produce ordinary
clarification or unsupported results. Hindi `कल` is ambiguous between
yesterday and tomorrow, so the planner asks the operator to specify a date or
clear range instead of choosing one.

`interpretation.language` reports the detected language and
`interpretation.normalized_prompt` shows the locally mapped text. No prompt is
sent to an external translation service. Unit examples assert identical
structured status, intent, attributes, location, topology camera scope, and
time range for equivalent supported English, Malayalam, Manglish, and Hindi
prompts.

## Conversational refinement

`POST /v2/sites/{site}/search-plans/{plan}/follow-up` accepts a new prompt
against a saved prompt plan. A follow-up with no date inherits the prior time
range; one with no place inherits the previous camera scope. Explicit new
locations replace the old scope; `also`, `add`, or `include` unions the new
location cameras with the old scope. Location exclusions remove matching
cameras. Unspecified appearance terms, ordering, and result quantity carry
forward. A new plan is created for review and never starts processing
automatically. The old plan, results, and topology revision are retained.

The `/investigate` screen provides a refinement field after a ready plan and
shows the new proposed scope. An operator can edit it and start the new plan
using the existing on-demand flow.

## Limits and verification

Supported vocabulary and refinement rules are finite. The feature does not
translate arbitrary prose, infer a location alias, or resolve Hindi relative
date ambiguity without clarification. Unsupported languages return a
clarification. These boundaries keep translated prompts from silently
changing scope.

Unit coverage compares equivalent structured plans in four language forms,
checks ambiguous Hindi `कल`, and checks inherited time/camera scope plus
quantity/order changes and added locations. The live API and browser route
should be verified against the SCOUT demo site after each M10 update.
