# HEA v1.10.0 — Integration Matrix

**Release:** 1.10.0 — EFES P4 Core Affect & Mood Dynamics  
**Runtime status:** projector and caller-driven mood dynamics are available as standalone components; Host integration deferred.

| Component | State | Notes |
|---|---|---|
| P0 contracts | Implemented | Events, dimensions, profiles, modulators. |
| P1 Appraisal Engine | Implemented | Versioned appraisal schema/evaluators. |
| P2 Emotion Episode | Implemented | Immutable episode snapshots/lifecycle. |
| P3 Emotion Graph | Implemented | Concurrent episodes and typed relations. |
| P4 Core Affect state | Implemented | Two axes: valence/arousal; dominance excluded. |
| P4 Core Affect projector | Implemented | Explicit versioned coefficients, no built-in psychological defaults. |
| P4 Mood Dynamics | Implemented | Caller-driven first-order filter with explicit baseline/time constants. |
| Mood persistence | Not implemented | No memory writes. |
| Autonomous mood timer | Not implemented | All update/decay calls are explicit. |
| Emotion categorization | Not implemented | No label mapping. |
| Sentiment dispositions | Not implemented | No durable target relations. |
| Motivation | Not implemented | No proposals yet. |
| Host/runtime/LLM/GS/avatar/ACP | Deferred/unchanged | No automatic integration or action authority. |
| Legacy EFES | Unchanged | AffectVector with dominance and efes-affect-v1 retained. |

## Boundaries

- Projection requires explicit versioned weights and known numeric appraisal dimensions.
- Unknown inputs keep their target axis UNKNOWN.
- INFERRED source dimensions remain epistemically inferred after projection.
- Mood filter constants are software parameters; they are not human mood durations.
- Mood updates and decay are explicitly invoked and never run in the background.
