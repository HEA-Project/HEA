# EFES — Regulation Engine (I6)

**Release:** HEA 1.25.0  
**Module:** `hea.efes.core.regulation`  
**Status:** Implemented; proposal-only  
**Schema:** 1  
**Algorithm:** `efes-regulation-v1`

## Purpose

The RegulationEngine evaluates explicit, versioned policies against caller-supplied immutable target snapshots. It emits zero or more typed RegulationProposal objects. It never applies proposals, mutates source state, invokes handlers, schedules jobs, grants capabilities or executes external actions.

The Host remains responsible for authorization, exact target ownership, expected revision, bounds, TTL, budget, atomic application and receipt logging.

## Operations

- **BOUND:** proposes a numeric interval for one named dimension.
- **DECAY_TO_BASELINE:** references a versioned, already-registered decay configuration.
- **ABSTAIN:** explicitly declines a change.
- **REQUEST_REASSESSMENT:** includes only fresh event references and a decremented explicit budget.
- **HOLD:** asks the owner to retain the current state.

Each operation has an exact parameter schema. Unknown parameter keys, callbacks, executable code, tool names and arbitrary payloads are rejected.

## API

```python
from datetime import datetime, timezone
from hea.efes import (
    EvidenceStatus, RegulationDimensionSnapshot, RegulationTargetSnapshot,
    RegulationRule, RegulationPolicy, RegulationOperation,
    RegulationComparator, RegulationEngine,
)

target = RegulationTargetSnapshot(
    target_module="core_affect",
    target_state_ref="affect:current",
    revision=3,
    observed_at=datetime.now(timezone.utc),
    dimensions=(
        RegulationDimensionSnapshot(
            "valence", 0.9, EvidenceStatus.OBSERVED, ("event:source",)
        ),
    ),
    source_refs=("event:source",),
)
rule = RegulationRule(
    rule_id="bound-valence",
    target_module="core_affect",
    dimension="valence",
    comparator=RegulationComparator.GREATER_THAN,
    threshold=0.8,
    operation=RegulationOperation.BOUND,
    parameters={"minimum": -0.5, "maximum": 0.5},
)
policy = RegulationPolicy("regulation.policy", "1", (rule,))
proposals = RegulationEngine().evaluate(
    (target,), policy, evaluated_at=datetime.now(timezone.utc)
)
```

The Host must validate the target module and current revision again before considering a proposal. A proposal is not authorization to mutate state.

## Safety and consistency

- UNKNOWN evidence can emit only ABSTAIN or HOLD and cannot claim supporting provenance.
- INFERRED evidence is not promoted. By default only OBSERVED and DERIVED evidence can trigger state-changing proposals; callers may declare a stricter policy.
- Stale targets are skipped with diagnostics. Future-dated inputs are rejected.
- Request reassessment requires fresh event references not present in the caller-supplied processed-event set, and consumes an explicit budget. Only one reassessment proposal may be emitted per evaluation.
- Proposals contain the exact expected revision, bounded parameters, creation time and expiry time.
- Proposal IDs are content-derived and include schema/algorithm versions; edited serialized proposals fail validation.
- Evaluation is deterministic and bounded. There are no timers, background tasks, retries or state writes.

## Integration boundary

I6 does not connect itself to Host, P10, P11, P13, Memory, ACP, LLM or external tools. I8 will add the optional Host-mediated event/persistence path. Even then, the Host and the owning module—not RegulationEngine—must authorize and apply any approved transition.
