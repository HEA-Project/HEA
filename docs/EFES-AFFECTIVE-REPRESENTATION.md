# EFES — AffectiveRepresentation (I5)

**Release:** HEA 1.24.0  
**Module:** `hea.efes.core.representation`  
**Status:** Implemented; read-only snapshot builder  
**Schema:** 1  
**Algorithm:** `efes-affective-representation-v1`

## Purpose

`AffectiveRepresentation` is a derived, deterministic view over explicitly supplied EFES source objects. It provides one bounded snapshot with references and minimal summaries for appraisal profiles, active emotion episodes, EmotionGraph, CoreAffectState, MoodState, active SentimentDisposition revisions, current MotivationalTendency proposals, and ArbitrationResult records.

It is a software representation only. It does not claim that HEA feels, has subjective experience, or identifies a person's emotions.

## API

```python
from datetime import datetime, timezone
from hea.efes import AffectiveRepresentationBuilder, AffectiveStateRefs

builder = AffectiveRepresentationBuilder()
snapshot = builder.build(
    AffectiveStateRefs(
        appraisal_results=(),
        episodes=(),
        emotion_graph=None,
        core_affect=None,
        mood=None,
        sentiment_dispositions=(),
        motivational_tendencies=(),
        arbitration_results=(),
    ),
    generated_at=datetime.now(timezone.utc),
)
```

A source set to `None` is unavailable. An empty tuple means the source was queried and no matching records were present. An available source may still carry `EvidenceStatus.UNKNOWN`; this is not replaced by a fabricated neutral value. `INFERRED` remains `INFERRED`.

## Consistency rules

- All inputs are typed P1–P6/I4 objects; raw text, prompts, transcripts, audio and payload dictionaries are not accepted as builder inputs.
- Only the minimal metadata required for a snapshot is emitted. Appraisal dimensions are summarized by count; source payload values are not copied.
- Episode summaries include active episodes only. Dispositions require ACTIVE status and an unexpired validity interval. Motivational tendencies require a future expiry.
- A missing source is marked UNAVAILABLE. A source older than `max_source_age_seconds` is retained with STALE status and a diagnostic; it is never silently refreshed.
- Future-dated source timestamps and unsupported source schema versions are rejected. One representation never silently combines an unsupported schema.
- The builder does not mutate any input, manager, graph, store, or source module.
- A SHA-256-derived identifier binds the canonical serialized snapshot. Tampered content therefore fails round-trip validation.
- Source and summary limits are bounded; default maximum references per snapshot is 512 and maximum serialized component summary is 256 KiB.

## Evidence and time

The builder uses the strictest available evidence status in each aggregate: UNKNOWN, then INFERRED, then DERIVED, then OBSERVED. An UNKNOWN evidence status is separate from source availability. Timestamps are normalized to UTC. Staleness is evaluated at the explicit `generated_at` value; there are no timers or background jobs.

## Persistence and Host

I5 introduces no persistence. AffectiveRepresentation is derived and optional; it must not be used as a replacement for source records. I8 may add an explicit, allowlisted P10 adapter if the integration contract and size/retention requirements justify it. The Host remains responsible for authorization and lifecycle.

## Non-goals

No user/person/relationship profiling, attachment model, raw-text sentiment classification, autonomous regulation, external actions, LLM calls, model training, new dependency or psychological calibration is part of I5.
