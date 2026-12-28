# HEA v1.9.0 — Integration Matrix

**Release:** 1.9.0 — EFES P3 Emotion Graph  
**Runtime status:** immutable in-memory graph component; runtime persistence/integration deferred.

| Component | State | Notes |
|---|---|---|
| P0 contracts | Implemented | Structured events, dimensions, profiles and modulator contracts. |
| P1 Appraisal Engine | Implemented | Versioned schema and dimension evaluators. |
| P2 Episode Core | Implemented | Immutable episode snapshots and lifecycle transitions. |
| P3 Emotion Graph | Implemented | Multiple episodes, typed endpoints, bounded edges and graph revisions. |
| Automatic relation inference | Not implemented | No text/LLM parsing or learned topology. |
| Episode manager/retention | Not implemented | No TTL, scheduler or persistent episode store. |
| Core Affect / Mood Dynamics | Not implemented in P3 | Legacy vector remains unchanged. |
| Sentiment dispositions | Not implemented | No durable target relationships. |
| Motivation | Not implemented | No action proposals. |
| Host/runtime/memory integration | Deferred | No automatic writes or event orchestration. |
| LLM / GS / avatar / ACP | Unchanged | No new connections. |
| Legacy EFES engine | Unchanged | efes-affect-v1 remains. |

## Boundaries

- Graph updates are immutable snapshot operations.
- Up to 128 total episodes, 64 active episodes and 512 edges.
- Relations are typed structural records, not inferred causal facts.
- Component relations validate endpoint existence, values and evidence states.
- No graph relation provides an action capability.
