# EFES I1 — Emotion Profile Contracts

**Release:** HEA 1.20.0
**Increment:** I1 — Profile contracts and validators
**Status:** Implemented; contracts only

## 1. Scope

I1 adds immutable, versioned data contracts for declarative emotion profiles and their future match results. It does not implement profile matching, emotion episode management, sentiment dispositions, regulation, persistence or Host integration.

The new code is isolated in src/hea/efes/core/profiles.py. It uses the Python standard library and the existing P0 contracts (EvidenceStatus, EventProvenance, NumericScale and EFESContractError). It does not change AppraisalProfile, AppraisalEngine, the legacy affect engine or the P10/P13 boundaries.

## 2. Public contracts

The following names are exported from hea.efes:

| Contract | Responsibility |
|---|---|
| ProfileDefinition | Immutable versioned profile definition. |
| EmotionProfile | Domain-language alias of ProfileDefinition. |
| ProfileCondition | Declarative condition over one appraisal dimension. |
| EvidencePolicy | Allowed evidence statuses and minimum provenance references. |
| ConditionEvaluation | Sanitized outcome for one profile condition. |
| ProfileMatch | Versioned, provenance-bearing result envelope. |
| ProfileConditionOperator | Operators specific to profile conditions; does not replace P5 ConditionOperator. |
| ConditionResultStatus | SATISFIED, NOT_SATISFIED or INDETERMINATE. |
| ProfileMatchStatus | MATCH, NO_MATCH or INDETERMINATE. |
| ProfileContractError | Contract validation error. |

Validators:
- validate_profile_definition(value)
- validate_profile_match(value)
- validate_profile_catalog(profiles)

Deserialization uses strict field sets. Unknown fields and unsupported schema versions are rejected rather than silently ignored.

## 3. ProfileDefinition

A definition carries:
- profile_id, name, version, description, schema_version;
- required_dimensions and optional_dimensions;
- one or more conditions;
- valid_event_types;
- a bounded JSON component_template;
- an EvidencePolicy;
- enabled, created_by, optional reviewed_by;
- optional foundation_refs and timezone-aware created_at.

Required and optional dimension names are lowercase snake_case, unique and disjoint. Each required dimension must have at least one required condition. Optional conditions can inform later matching but do not block a match when their evidence is missing. A condition must target a dimension declared by the profile.

The catalog validator limits the catalog to 256 definitions and rejects duplicate (profile_id, version) pairs. Multiple versions of the same profile ID are allowed, so profile evolution is explicit.

## 4. Declarative conditions

ProfileCondition supports:
- EQUALS and NOT_EQUALS for scalar or bounded structured JSON values;
- GREATER_THAN, GREATER_OR_EQUAL, LESS_THAN and LESS_OR_EQUAL for numeric values with an explicit NumericScale;
- IN for a bounded list of scalar candidates of one consistent type.

Numeric conditions reject booleans, NaN, infinity, missing scales and out-of-scale values. The schema accepts data only: no Python source, callable, expression language, eval, dynamic import or user-provided code is interpreted.

The profile condition enum is named ProfileConditionOperator at the public package level to preserve the existing P5 ConditionOperator API.

## 5. Evidence and ProfileMatch

A result identifies the exact profile ID/version, input event and appraisal profile, evaluation timestamp, algorithm metadata, producer, correlation ID, source references, provenance, diagnostics and schema version.

Each ConditionEvaluation records only the condition ID, target dimension, result, evidence status, required/optional flag and source references. It does not copy raw appraisal values, prompts, transcripts or conversation text.

Aggregate rules enforced by the contract:
1. Any unknown required dimension or indeterminate required condition forces INDETERMINATE.
2. NO_MATCH requires at least one failed required condition and no unknown required dimensions.
3. MATCH requires all required conditions to be satisfied.
4. Unknown optional conditions do not block a match.
5. coverage equals the fraction of required dimensions with known evidence; it is not a probability.
6. A determinate output preserves the least certain required evidence status. INFERRED cannot be upgraded to DERIVED or OBSERVED.
7. An indeterminate aggregate must carry EvidenceStatus.UNKNOWN.
8. Source references must contain both the event and appraisal-profile IDs, and provenance references must be included in the source-reference set.

confidence is optional and is not calibrated. I1 does not assign it automatically.

## 6. Immutability and limits

All contracts are frozen dataclasses. Nested JSON mappings are recursively immutable and are copied on input. Profile templates, structured condition values and candidate lists have explicit byte/count/depth bounds. Timestamps must be timezone-aware and are normalized to UTC.

## 7. Example

~~~python
from hea.efes import (
    EvidencePolicy,
    EvidenceStatus,
    NumericScale,
    ProfileCondition,
    ProfileConditionOperator,
    ProfileDefinition,
)

profile = ProfileDefinition(
    profile_id="experimental.goal-progress",
    name="Experimental goal progress",
    version="1.0.0",
    description="Experimental appraisal pattern for a declared task objective.",
    required_dimensions=("goal_relevance",),
    optional_dimensions=("novelty",),
    conditions=(
        ProfileCondition(
            condition_id="condition:goal-relevance",
            dimension="goal_relevance",
            operator=ProfileConditionOperator.GREATER_OR_EQUAL,
            expected=0.5,
            scale=NumericScale(0.0, 1.0),
        ),
        ProfileCondition(
            condition_id="condition:novelty",
            dimension="novelty",
            operator=ProfileConditionOperator.IN,
            expected=("low", "medium"),
            required=False,
        ),
    ),
    valid_event_types=("task.progress",),
    component_template={"components": {"kind": "appraisal-pattern"}},
    evidence_policy=EvidencePolicy(
        allowed_statuses=(EvidenceStatus.OBSERVED, EvidenceStatus.DERIVED)
    ),
    created_by="hea.profile-author",
)
~~~

This example is a schema demonstration only. It is not registered as a default profile and makes no claim about universal emotional signatures.

## 8. Verification and limitations

I1 adds a dedicated synthetic test module. Its tests cover serialization round trips, deep immutability, numeric and structured conditions, UNKNOWN semantics, provenance, version rejection, catalog limits and public API compatibility.

The profile contracts are evaluated by the separate I2 EmotionProfileEngine; I2 is not registered with Host or AppraisalEngine. I3 now coordinates matching results with P2 episode snapshots through the in-memory EpisodeManager. Synthetic contract tests do not establish psychological validity, emotion recognition accuracy, consciousness or subjective experience. See [EFES I2 — EmotionProfileEngine](EFES-PROFILE-ENGINE.md) and [EFES I3 — EpisodeManager](EFES-EPISODE-MANAGER.md).
