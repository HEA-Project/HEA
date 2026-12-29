# EFES I9 — Explicit Appraisal Context Modulators

**Release:** HEA 1.29.0  
**Status:** Implemented; explicit, deterministic, caller-driven context modulation.

## Purpose

I9 implements the modulator contracts already defined by P0/P15/P18. A trusted application may provide structured context signals to adjust selected numeric appraisal dimensions before profile matching. The module does not infer context from text, conversation, audio, images or user attributes.

## Contracts

- `ModulatorSignal`: opaque signal ID, numeric value, declared `NumericScale`, `EvidenceStatus` and provenance.
- `ContextAdjustment`: target appraisal dimension, input signal key and explicit gain.
- `NumericContextModulator`: normalizes a context signal to [-1, 1] and applies a configured additive delta to exactly one declared numeric dimension.
- `ModulatorPipeline`: applies an explicitly ordered list of trusted modulators and emits a sanitized per-stage trace.
- `ModulationPipelineResult`: final immutable AppraisalProfile plus stage traces.

A modulator must declare all input keys (including `evaluated_at`) and all target dimensions in its `ModulatorSpec`. `apply_modulator` remains the shared enforcement boundary: the result must be a new child profile, preserve event/evaluator/algorithm/schema identity and change only declared dimensions.

## Numeric behavior

For a signal value (x) on a declared scale ([a,b]):

```text
normalized = 2 * ((x - a) / (b - a)) - 1
candidate  = target_value + gain * normalized
```

The target's own NumericScale is authoritative. A candidate outside that range is rejected; it is not silently clamped. Coefficients are explicit engineering parameters and have no universal psychological interpretation.

## Epistemic behavior

- UNKNOWN source dimension or UNKNOWN context signal causes abstention for that adjustment.
- INFERRED input propagates INFERRED to the adjusted output.
- Evidence status cannot be upgraded.
- Provenance includes the original source, context source, modulator ID and signal ID.
- Confidence is set to `None`; combining sources does not create calibrated confidence.
- Missing context, undeclared keys, incompatible types and range violations fail explicitly.

## Execution model

No modulators are enabled automatically. The caller constructs a reviewed modulator list, provides exactly one context mapping per configured module and calls `ModulatorPipeline.run()`. The pipeline is synchronous, bounded to 16 modules and 32 adjustments per module. It does not write memory, schedule background work, modify Host policy or execute actions.

## Example

```python
from datetime import datetime, timezone
from hea.efes import (
    ContextAdjustment, EvidenceStatus, ModulatorPipeline,
    ModulatorSignal, ModulatorSpec, NumericContextModulator, NumericScale,
)

spec = ModulatorSpec(
    modulator_id="modulator:task-context",
    version="1.0.0",
    input_keys=("evaluated_at", "task_relevance"),
    target_dimensions=("goal_congruence",),
    algorithm_version="task-context-adjust-v1",
)
modulator = NumericContextModulator(
    spec,
    (ContextAdjustment("goal_congruence", "task_relevance", gain=0.10),),
)
signal = ModulatorSignal(
    "signal:task-relevance", 0.75, EvidenceStatus.OBSERVED,
    NumericScale(0.0, 1.0, "ratio"), ("event:task-context",),
)
result = ModulatorPipeline((modulator,)).run(
    appraisal_profile,
    {
        "modulator:task-context": {
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "task_relevance": signal.to_dict(),
        }
    },
)
```

The gain above is illustrative only. Production coefficients require a documented engineering rationale and independent evaluation.

## Tests

`tests/test_efes_modulators.py` covers scale normalization, UNKNOWN abstention, INFERRED propagation, provenance, range rejection, exact input declarations, deterministic stage order and pipeline bounds. Tests use synthetic signals; they do not validate psychological accuracy.

## I11 — Stage outcomes and configuration fingerprint (HEA 1.30.0)

Each ModulatorTrace now records a one-based stage_index, the dimensions
changed, the dimensions skipped, and a reason for each abstention:

- target_unknown: the source appraisal dimension was UNKNOWN;
- context_unknown: its structured context signal was UNKNOWN;
- target_and_context_unknown: both were UNKNOWN.

The derived outcome is applied, abstained or no_change. It describes
execution mechanics only; it is not an emotional state label.

ModulatorPipeline.fingerprint and the corresponding
ModulationPipelineResult.pipeline_fingerprint are SHA-256 digests of the
ordered, declared pipeline manifest (module identity/version, algorithm
version, input/target declarations, implementation type and, for
NumericContextModulator, the declared adjustment coefficients). Reordering
or changing a declared gain changes the fingerprint. The fingerprint does not
include runtime context values or appraisal data. Custom modulators should
encode every behaviorally relevant configuration value in their declared
version/spec so the manifest remains meaningful.

ModulationPipelineResult validates that stage indexes are contiguous, each
stage consumes the preceding stage's output profile, and the final stage
produces the returned profile. This makes the trace chain internally
consistent without changing the appraisal calculations.
