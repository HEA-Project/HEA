# HEA v1.8.0 — Integration Matrix

**Release:** 1.8.0 — EFES P2 Emotion Episode Core  
**Runtime status:** episode data model implemented; episode manager and runtime integration deferred.

| Component | State | Notes |
|---|---|---|
| P0 contracts | Implemented | Event, appraisal, evidence and modulator contracts. |
| P1 appraisal engine | Implemented | Structured appraisal evaluation and diagnostics. |
| P2 episode core | Implemented | Immutable episode snapshot, appraisal components, serialization and lifecycle. |
| Episode lifecycle | Implemented | ACTIVE -> RESOLVED or SUPERSEDED only. |
| Episode manager | Not implemented | No active-episode store or replacement policy. |
| Emotion graph | Not implemented | No nodes/edges graph runtime yet. |
| Coexisting episodes | Not implemented | Next phase. |
| Core Affect / Mood | Not implemented by P2 | Legacy affect vector remains unchanged. |
| Dispositions / motivation | Not implemented | No proposals or durable relations. |
| Host/runtime integration | Deferred | No automatic episode creation or persistence. |
| LLM / GS / avatar / ACP | Unchanged | No connection. |
| Legacy EFES engine | Unchanged | efes-affect-v1 retained. |

## Boundaries

- P2 creates an episode snapshot from AppraisalRunResult.
- UNKNOWN appraisal dimensions remain present as UNKNOWN components.
- No category label is inferred.
- Lifecycle transitions are immutable, bounded and time-monotonic.
- No persistent store or concurrent episode manager is included.
