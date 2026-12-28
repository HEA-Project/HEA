# EFES I4 — SentimentDisposition

**Release:** HEA 1.23.0
**Increment:** I4 — versioned non-personal dispositions
**Status:** Implemented; structured evidence and optional P10 encryption

## 1. Scope and boundary

I4 adds a typed model for an evaluative software disposition toward an explicitly registered non-personal object. It is an operational EFES construct, not a claim about human sentiment, attachment, preference or subjective experience.

Permitted target kinds are:
- `CONCEPT`
- `PROJECT`
- `TASK`
- `SOFTWARE_COMPONENT`
- `ARTIFACT`
- `TECHNICAL_RESOURCE`

The application must register each target in `NonPersonalTargetRegistry` before the sentiment engine or store will accept it. A bare string, unregistered target, object registered in another registry, or personal namespace is rejected. The reference is an opaque identifier; no target display name, biography, personal attributes or free text are stored.

The registry is an explicit application trust boundary, not a semantic entity classifier. The caller responsible for registration must verify that a reference truly denotes a permitted non-personal object; syntactically disguising a person as a project cannot be solved by an identifier parser alone. Known personal/account/relationship namespaces are also rejected at contract boundaries.

I4 does not:
- process conversations, prompts, transcripts, web pages, audio or user mentions;
- infer dispositions from mention frequency;
- accept human/person/relationship targets, create attachment or model dependency;
- use an LLM as the source of truth;
- change permissions, priorities of external handlers, security policy or Host authority;
- execute actions, timers, background work or automatic persistence.

## 2. Public API

~~~python
from datetime import datetime, timezone
from hea.efes import (
    NonPersonalTargetRegistry,
    SentimentTargetKind,
    SentimentEngine,
    SentimentEvaluationPolicy,
    SentimentEvidence,
    SentimentDirection,
    SentimentStore,
)

now = datetime.now(timezone.utc)
registry = NonPersonalTargetRegistry()
target = registry.register(
    "project:hea",
    SentimentTargetKind.PROJECT,
    registered_by="application.registry",
    registered_at=now,
)
engine = SentimentEngine(registry)
store = SentimentStore(registry)  # in-memory; no persistence

update = engine.propose_update(
    target,
    evidence_batch,
    versioned_policy,
    evaluated_at=now,
)
receipt = store.append_revision(update)
current = store.retrieve("project:hea")
~~~

The engine emits a `DispositionUpdate`; it does not write the store. `SentimentStore.append_revision()` is an explicit commit boundary. It checks the expected previous revision and rejects stale proposals.

## 3. Structured evidence and policy

`SentimentEvidence` contains only:
- `evidence_id`, `target_ref`, `event_ref`;
- `direction`: `SUPPORTS` or `OPPOSES`;
- `strength` in [0,1], as an algorithmic evidence weight, not emotional intensity;
- `EvidenceStatus`: OBSERVED, DERIVED or INFERRED (UNKNOWN evidence is rejected);
- `observed_at`, bounded `provenance`;
- optional `importance` in [0,1], a software priority parameter.

There is no text/content/raw-payload field. Evidence must refer to the same registered target, include the event reference in provenance, use a unique evidence ID, and have a timezone-aware timestamp. Future evidence is rejected.

`SentimentEvaluationPolicy` is explicitly versioned and declares:
- allowed evidence statuses;
- maximum evidence age window and disposition validity duration;
- minimum and maximum evidence count;
- contradiction handling;
- whether optional valence or importance fields may be emitted.

The engine ignores evidence outside the age window or with a disallowed status. It never turns those records into neutral evidence. If fewer than the configured minimum number of evidence records remain, stance is `UNRESOLVED`, evidence status is `UNKNOWN`, and supporting event references are empty.

## 4. Stance and optional fields

| Evidence/policy condition | Stance |
|---|---|
| Sufficient positive-direction evidence only | POSITIVE |
| Sufficient negative-direction evidence only | NEGATIVE |
| Both directions + PRESERVE_AMBIVALENCE | AMBIVALENT |
| Both directions + UNRESOLVED | UNRESOLVED |
| Both directions + DOMINANT_DIRECTION | Dominant side only when the normalized net ratio meets the declared threshold; otherwise UNRESOLVED |
| Insufficient evidence or only zero-strength signals | UNRESOLVED |

`UNRESOLVED` and `AMBIVALENT` are distinct. The former has insufficient or intentionally unresolved direction; the latter preserves known evidence in both directions under policy.

If `emit_valence=True`, valence is the normalized signed evidence balance in [-1,1]. If `emit_importance=True`, the output importance is the maximum declared evidence priority, but only when every selected evidence item provides it. These are computational policy outputs, not human feeling intensity or personal preference scores.

`confidence` is always `None` in I4. No calibrated confidence model is implemented. Evidence status propagates the least certain selected source; INFERRED is never upgraded to OBSERVED or DERIVED.

## 5. SentimentDisposition and revision identity

A `SentimentDisposition` contains the target and policy identity, stance, optional valence/importance, evidence status, optional confidence, provenance, opaque supporting event references, created/updated/valid-until timestamps, revision, algorithm/schema versions and lifecycle status.

The stable `disposition_id` is derived from:

`(target_ref, policy_id, policy_version)`

Each target/policy version therefore has one revision sequence. A new policy version creates a separate disposition identity. Each update increments the revision and preserves `created_at`; `updated_at` must be strictly monotonic.

A store replay of an identical revision is idempotent. A proposal based on an old revision is rejected. A new revision supersedes the earlier ACTIVE revision in the store's history view; the earlier revision object remains immutable.

## 6. Store lifecycle, expiry and deletion

`SentimentStore` is bounded, thread-safe and in-memory by default. It provides:
- `append_revision(update)`;
- `retrieve(target_ref, policy_id=None, include_history=False, at=None)`;
- `get_history(disposition_id)`;
- `retract(disposition_id, reason_code, retracted_at)`;
- `expire_due(at)`;
- `export_target(target_ref, policy_id=None)`;
- `delete_all()`.

An explicit expiry call creates an EXPIRED revision; no timer is started. A read with `at` may report an ephemeral EXPIRED view without modifying stored state. A retracted or expired disposition can be reactivated only with a new supporting event, and an expired one only after its validity boundary.

Retraction is an append-only terminal revision, not physical deletion. `delete_all()` explicitly deletes the complete in-memory store and, when configured, its one P10 logical record. I4 does not expose per-target erasure because the P10 adapter stores the aggregate snapshot as one encrypted state family. Physical deletion is not a forensic-erasure guarantee for external backups or copies.

Default bounds:
- 256 registered target references;
- 64 evidence records per policy evaluation;
- 128 revisions per disposition;
- 1,024 total stored revisions;
- 128 provenance references per disposition;
- 1,000,000 bytes for one serialized sentiment snapshot.

A capacity error is explicit; history is never silently evicted.

## 7. Optional encrypted P10 persistence

Persistence is **disabled by default**. Constructing `SentimentStore(registry)` never creates or accesses a database.

To persist, the caller must create the existing P10 `EFESStatePersistence` adapter with `EFESStateKind.SENTIMENT_DISPOSITIONS` explicitly in its allowlist, then pass that adapter to `SentimentStore`. The adapter stores one bounded `SentimentDispositionSnapshot` using the existing encrypted memory subsystem. I4 introduces no second cryptographic implementation.

On restart, the application must rebuild/register the allowed non-personal target registry before loading the snapshot. An unknown or mismatched target causes restore to fail closed. P10 retention and its explicit deletion semantics still apply. No Host/runtime integration or automatic allowlist change occurs.

## 8. Errors and verification

The I4 API exports typed target, policy, evidence, disposition, capacity, stale-update and persistence errors. Serialization is strict: missing and extra fields, unsupported schema versions and malformed references are rejected.

Tests are in:
- `tests/test_efes_sentiment.py`
- `tests/test_efes_sentiment_persistence.py`

They cover target restrictions, registry ownership, evidence validation/windows, all stance branches, UNKNOWN/INFERRED propagation, policy-controlled metrics, deterministic identities, revision concurrency/idempotency, expiry, retraction, explicit deletion and encrypted P10 round trips.

These are synthetic engineering tests. They do not establish psychological validity, real-world sentiment accuracy, emotion recognition, consciousness or subjective experience.

## 9. Next increment

I4 does not implement `AffectiveRepresentation`; I5 will build a read-only snapshot from validated source references and report missing/stale components without inventing neutral values.
