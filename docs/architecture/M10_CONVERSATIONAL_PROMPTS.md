# M10 conversational and multilingual prompts

M10 adds an offline phrase-mapping subset for English, Malayalam, Manglish,
and Hindi, plus plan-scoped conversational refinement. It is deliberately not
a general translator or an unconstrained language model. Every normalized
prompt still goes through the M6 deterministic validator and the same site
registry and time-zone checks.

## Multilingual subset

The supported lexicon covers common people, colors, clothing, selected object
and activity words, nearby registered places, today/yesterday, and the `past
24 hours` range. Object and activity phrases still receive M9's explicit
unavailable capability result; normalization only makes their intent
classification consistent across languages. Site location names should be
entered exactly as they appear in Camera registry. English postpositions such
as `near` can appear before or after the registered name in a mapped prompt.
Unknown phrases remain visible in `normalized_prompt` and produce ordinary
clarification or unsupported results. Hindi `कल` is ambiguous between
yesterday and tomorrow, so the planner asks the operator to specify a date or
clear range instead of choosing one.

`interpretation.language` reports the detected language and
`interpretation.normalized_prompt` shows the locally mapped text. No prompt is
sent to an external translation service. Unit examples assert identical
structured status, intent, attributes, location, topology camera scope, and
time range for equivalent supported English, Malayalam, Manglish, and Hindi
prompts. Equivalent object and activity prompts also keep the same typed
unsupported intent across the four tested languages.

## Conversational refinement

`POST /v2/sites/{site}/search-plans/{plan}/follow-up` accepts a new prompt
against a saved prompt plan. A follow-up with no date inherits the prior time
range; one with no place inherits the previous camera scope. Explicit new
locations replace the old scope; `also`, `add`, or `include` unions the new
location cameras with the old scope. Location exclusions remove matching
cameras. Unspecified appearance terms, ordering, and result quantity carry
forward; `change to ... instead` replaces prior appearance terms. A new plan is
created for review and never starts processing
automatically. The old plan, results, and topology revision are retained.

The `/investigate` screen provides a refinement field after a ready plan and
shows the new proposed scope. An operator can edit it and start the new plan
using the existing on-demand flow.

Follow-up scope edits were checked for inheriting context, replacing a place,
adding a place in English and Malayalam, excluding a place, changing result
order/quantity, and replacing appearance attributes. An unknown place remains
a clarification instead of falling back silently to all cameras.

## Limits and verification

Supported vocabulary and refinement rules are finite. The feature does not
translate arbitrary prose, infer a location alias, or resolve Hindi relative
date ambiguity without clarification. Unsupported languages return a
clarification. These boundaries keep translated prompts from silently
changing scope.

Unit coverage compares equivalent structured plans in four language forms,
checks object/activity intent parity and ambiguous Hindi `कल`, and checks
inherited time/camera scope plus quantity/order changes, attribute replacement,
and location add/replace/exclude. Live verification on the SCOUT demo confirms
that a follow-up creates a new plan, inherits time, and replaces red jacket
with blue shirt; a Manglish activity request receives the same explicit M9
limitation. The production UI build and API health check pass.
