# EFES I10 — Sentiment Evaluation Trace

**Release:** HEA 1.29.0  
**Status:** Implemented; diagnostic-only API.

## Purpose

I10 adds an explainability surface for SentimentEngine without changing SentimentDisposition, its serialized schema, policy decisions or store lifecycle.

`SentimentEngine.evaluate_with_trace(...)` returns a `SentimentEvaluationResult` containing:
- the same `DispositionUpdate` that `propose_update(...)` returns;
- a `SentimentEvaluationTrace` describing the structured evidence included in that update.

## Trace contents

Each contribution includes only:
- evidence ID and opaque event reference;
- direction and algorithmic strength;
- evidence status and optional importance;
- observation timestamp.

The trace also contains excluded evidence IDs, positive and negative strength totals, normalized directional balance when defined, stance, target/policy identity and evidence status. It does not copy evidence text or source payloads.

## Compatibility and semantics

- `propose_update()` remains unchanged.
- `evaluate_with_trace()` calls the same proposal engine and wraps its result.
- The trace is diagnostic; it is not a second decision engine and cannot override the disposition.
- The normalized balance is a descriptive sum over included evidence, not a probability or human feeling intensity.
- outside_evidence_window and status_not_allowed explain the policy filters. Both are retained when an item fails both checks.
- Future-dated evidence, duplicate IDs, cross-target evidence and over-capacity batches remain input errors, not silently excluded evidence.
- The trace is not persisted automatically.

## Example

```python
result = engine.evaluate_with_trace(
    target,
    evidence_batch,
    policy,
    previous_revision=previous,
    evaluated_at=now,
)

proposal = result.update
diagnostic = result.trace
print(diagnostic.to_dict())
```

## Tests

`tests/test_efes_sentiment_trace.py` verifies contribution totals, contradiction preservation, exclusion of stale evidence, parity with the original proposal API, and the absence of raw text fields. This is software explainability, not empirical sentiment validation.

## I11 — Evidence exclusion diagnostics (HEA 1.30.0)

SentimentEvaluationTrace.exclusions contains SentimentEvidenceExclusion
records with evidence ID, observed timestamp, declared epistemic status and
reason codes. The supported reasons mirror the proposal engine's actual
filters: outside_evidence_window and status_not_allowed. If both apply,
both reason codes are included. The existing excluded_evidence_ids field is
retained for simple consumers.

Trace creation still wraps the ordinary propose_update() result; it does not
recalculate or override stance, alter policy, or persist the trace. The
additional fields are diagnostic metadata and contain no raw text.
