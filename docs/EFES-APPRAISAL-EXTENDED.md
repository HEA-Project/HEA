# EFES I12 — Extended Appraisal Schema

**Release:** HEA 1.31.0
**Schema:** efes.appraisal.extended v1
**Status:** Implemented; opt-in
**Compatibility:** efes.appraisal.default v1 remains unchanged

## 1. Purpose

I12 introduces an optional expanded appraisal schema based on dimensions identified in the human-emotion research review. It extends the existing ten-dimensional default with six source-declared fields that can describe additional outcome appraisal, operational urgency, goal value and explicit normative context.

This is a schema extension, not a claim that human emotions can be measured by six universal numerical values. All added dimensions are optional, and their values are software inputs supplied by a declared producer.

## 2. Added dimensions

| Dimension | Type and scale | Intended representation |
|---|---|---|
| pleasantness_estimate | Numeric [-1, 1] | Source-declared appraisal of expected event consequences; not a subjective feeling report |
| urgency | Numeric [0, 1] | Declared operational urgency; not physiological arousal |
| outcome_importance | Numeric [0, 1] | Significance of expected consequences relative to configured system goals; not emotional intensity |
| goal_value | Numeric [0, 1] | Value assigned to the affected active goal by the configured goal model |
| social_norm_relevance | Numeric [-1, 1] | Declared relation to explicit social or normative references |
| responsibility_attribution | Categorical | self, other, shared, environment, system, not_applicable, undetermined |

All ranges are interface conventions for bounded software values. They are not psychometric scales or parameters calibrated against human participants. The responsibility category must come from explicit source rules; the engine does not infer personal blame.

## 3. Compatibility and API

The stable default remains:

~~~python
from hea.efes import build_payload_appraisal_engine

engine = build_payload_appraisal_engine()
~~~

To opt into the expanded dimension set:

~~~python
from hea.efes import (
    build_payload_appraisal_engine,
    extended_appraisal_schema,
)

schema = extended_appraisal_schema()
engine = build_payload_appraisal_engine(
    schema=schema,
    supported_event_types=("task.progress",),
)
~~~

The schema uses the ID efes.appraisal.extended and version 1. It contains all ten default dimensions plus the six additions. It does not modify, replace or silently migrate efes.appraisal.default v1.

## 4. Missing and invalid observations

Every added dimension is optional. If a source omits a field, its resulting AppraisalDimension is UNKNOWN with value=None, confidence=None and empty provenance. There is no default neutral, midpoint, zero or inherited previous value.

Numeric values outside the declared scale and categorical values outside the allowlist are rejected by the registered evaluator. The appraisal engine records a sanitized diagnostic and retains UNKNOWN for that dimension. Raw payload values and exception text are not copied into diagnostics.

## 5. Producer responsibilities

A producer must decide which event types it supports and which source is authorized to supply each added field. The payload adapter only reads explicitly named structured fields; it does not parse prose, prompt an LLM, inspect a person's face, interpret a voice, or infer mental states.

A supplied pleasantness estimate is an appraisal of expected consequences within the producer's configured task model. It is not CoreAffect valence and must not be described as a human feeling. Urgency is an operational appraisal and must not be treated as physiological arousal. Outcome importance and goal value are distinct from priority/urgency in the motivation subsystem.

## 6. Verification and limitations

The I12 tests verify schema separation, dimensions and scales, categorical allowlists, caller-supplied values, provenance, missing-value behavior and rejection of out-of-range or unsupported values.

Passing tests verifies software contracts only. It does not validate psychological accuracy, emotion recognition, human universality, consciousness or subjective experience.
