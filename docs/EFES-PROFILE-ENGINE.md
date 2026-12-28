# EFES I2 — EmotionProfileEngine

**Release:** HEA 1.21.0
**Increment:** I2 — deterministic profile evaluation
**Status:** Implemented; structured appraisal input only

## 1. Scope and boundary

I2 adds `EmotionProfileEngine` in `src/hea/efes/core/profile_engine.py`. It evaluates validated `ProfileDefinition` objects from I1 against one immutable `AppraisalProfile` from P0/P1 and creates one `ProfileMatch` result for each enabled, applicable definition.

The engine does not:
- ingest conversation text, prompts, transcripts, audio or images;
- derive missing appraisal dimensions or generate new evidence;
- select one profile as the winner when several patterns match;
- instantiate `component_template`, create or update emotion episodes, or mutate the appraisal;
- connect to Host, an LLM, memory, persistence, tools or external actions;
- assign a calibrated confidence value or claim psychological validity.

No default emotion catalogue was introduced. Profiles remain explicit, versioned configuration authored and reviewed outside this engine.

## 2. Public API

~~~python
from hea.efes import EmotionProfileEngine

engine = EmotionProfileEngine(profile_catalog)
matches = engine.evaluate(
    appraisal_profile,
    event_type="task.progress",
)
~~~

Constructor arguments:
- `profiles`: tuple/list of I1 `ProfileDefinition` objects. The I1 catalog validator enforces the 256-definition limit and duplicate `(profile_id, version)` rejection. Internally, definitions are sorted by ID/version for deterministic result order.
- `engine_id`, `algorithm_version`, `producer`: optional safe identifiers.

The required `event_type` argument is intentional. `AppraisalProfile` v1 does not store an event type, so the caller that owns the original event must pass it explicitly. A disabled profile or one that does not list this event type is skipped; the engine does not fabricate a `NO_MATCH` for an inapplicable profile.

Optional arguments:
- `evaluated_at`: timezone-aware timestamp. When omitted, the engine uses `AppraisalProfile.created_at`, making repeated evaluation of the same inputs reproducible.
- `correlation_id`: safe caller-provided identifier. Otherwise, a stable identifier is derived from the event and appraisal-profile IDs.

The result is an immutable tuple of `ProfileMatch` objects. Multiple profiles may independently return `MATCH`, `NO_MATCH` or `INDETERMINATE`.

## 3. Evaluation rules

Each declarative I1 condition is evaluated against the named appraisal dimension.

| Input condition | Condition result | Aggregate effect |
|---|---|---|
| Dimension absent | INDETERMINATE | Blocks a MATCH when required |
| Dimension status UNKNOWN | INDETERMINATE | Blocks a MATCH when required |
| Evidence status not allowed by EvidencePolicy | INDETERMINATE | Blocks a MATCH when required |
| Provenance count below policy minimum | INDETERMINATE | Blocks a MATCH when required |
| Evidence permitted and predicate true | SATISFIED | Required condition contributes to MATCH |
| Evidence permitted and predicate false | NOT_SATISFIED | Produces NO_MATCH when no required input is indeterminate |

Aggregate decision order:
1. Any indeterminate required condition makes the profile result `INDETERMINATE`. This takes precedence even if another required condition failed.
2. Otherwise, any failed required condition makes `NO_MATCH`.
3. Otherwise, all required conditions are satisfied and the result is `MATCH`.

Optional conditions are evaluated and retained in `condition_results`, but never decide the aggregate status. An unknown or failed optional condition cannot block or create a match.

`coverage` is the fraction of distinct required dimensions without indeterminate evidence. It is an input-completeness measure, not a probability. When the aggregate is determinate, the engine propagates the least certain required evidence status (OBSERVED, DERIVED, then INFERRED). INFERRED is preserved only when the profile policy permits it. Indeterminate aggregates use UNKNOWN.

## 4. Schema compatibility and bounded output

For every known dimension used by a profile, its `NumericScale` must exactly match the condition's declared scale. A mismatch raises `ProfileEngineCompatibilityError`; it is not silently treated as a failed predicate or missing evidence. Unknown/missing dimensions remain indeterminate because no value or scale is available to compare.

The engine preserves source references and does not truncate them. A condition dimension may contribute at most 128 references and each resulting ProfileMatch is limited to 128 unique source references. Exceeding the bound raises `ProfileEngineInputError`.

Condition results contain condition IDs, dimension names, statuses and source references only. Raw appraisal values are not copied into ProfileMatch diagnostics or results. Diagnostic entries are bounded machine-readable codes; they do not include payload text or exception details.

The engine exposes:
- `PROFILE_ENGINE_ID`
- `PROFILE_ENGINE_ALGORITHM_VERSION`
- `PROFILE_ENGINE_PRODUCER`
- `EmotionProfileEngine`
- `ProfileEngineError`
- `ProfileEngineInputError`
- `ProfileEngineCompatibilityError`

The existing P5 `ConditionOperator` API remains unchanged. I1 profile conditions use `ProfileConditionOperator`.

## 5. Determinism and identity

For identical profile definitions, appraisal-profile identity/content, event type and engine version, the engine produces the same ordered condition results, aggregate status, coverage and match IDs. The stable match ID is derived from profile ID/version, event ID, appraisal-profile ID and algorithm version; it does not change merely because an evaluation timestamp or correlation ID changes.

If callers supply `evaluated_at` or `correlation_id`, those explicit metadata values are preserved. The default timestamp comes from the appraisal profile rather than the wall clock.

The result includes both mandatory source identifiers (`event_id` and `appraisal_profile_id`) and provenance metadata. If the source-reference bound would be exceeded, evaluation fails explicitly instead of losing provenance.

## 6. Verification

The I2-specific suite is `tests/test_efes_profile_engine.py`. It covers:
- MATCH, NO_MATCH and INDETERMINATE;
- missing/UNKNOWN/inferred/disallowed evidence and provenance minimums;
- required vs optional conditions and coverage by dimension;
- numeric, categorical, IN and structured comparisons;
- simultaneous compatible profiles and conflicting outcomes without winner selection;
- disabled/inapplicable profiles, numeric scale compatibility and schema rejection;
- stable IDs, timestamps, correlation, serialization, provenance and source limits;
- public exports and immutability of input appraisal data.

The tests are synthetic software checks. They do not measure real emotion recognition accuracy or validate psychological constructs.

## 7. Next increment

I2 does not implement episode lifecycle or idempotent episode storage. I3 now provides `EpisodeManager` for duplicate prevention, lifecycle transitions and reappraisal rules; see [EFES I3 — EpisodeManager](EFES-EPISODE-MANAGER.md).
