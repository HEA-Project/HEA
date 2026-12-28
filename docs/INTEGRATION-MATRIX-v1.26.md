# HEA v1.26.0 — Integration Matrix

**Release:** 1.26.0 — HEA I7 OperationalNeed  
**Runtime status:** I1–I7 implemented as independently testable increments.

| Component | State | Notes |
|---|---|---|
| P0–P13 | Implemented baseline | Preserved. |
| P1–P6 | Implemented | I5 builds read-only representations; I6 consumes typed snapshots. |
| P7 Proposal Inbox | Implemented | I7 needs are not auto-submitted to the inbox. |
| P8 Host | Implemented | No automatic need scheduling or task dispatch. |
| P9 Evaluation | Implemented | Existing synthetic evaluation remains available. |
| P10 Persistence | Implemented | I7 result snapshots are ephemeral until I8. |
| P11 Concurrency | Implemented | Provider metadata registry is lock-protected; engine runs are pure. |
| P12 Research | Completed | No empirical psychological validity claim. |
| P13 Authorization | Implemented | I7 cannot grant capabilities or execute actions. |
| I1–I6 | Implemented | Preserved. |
| I7 OperationalNeed | Implemented | Eight metric families, explicit provider registry, fixed units/ranges, evidence/freshness checks, immutable need signals and bounded TTL. |
| I8 Host integration | Pending | Last increment: mediated events, opt-in persistence and integration verification. |

## I7 boundary

I7 accepts immutable typed metrics supplied by an explicitly registered provider. It does not collect telemetry or read OS/hardware data. It emits scheduler-oriented needs based on declared policies; priority and urgency are scheduling metadata, not affective intensity. No resource is reserved and no task is started. Missing/UNKNOWN evidence is explicit and no zero/neutral value is fabricated.
