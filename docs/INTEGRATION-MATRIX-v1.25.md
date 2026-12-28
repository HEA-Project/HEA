# HEA v1.25.0 — Integration Matrix

**Release:** 1.25.0 — EFES I6 Regulation Engine  
**Runtime status:** I1–I6 implemented as independently testable increments.

| Component | State | Notes |
|---|---|---|
| P0–P13 | Implemented baseline | Preserved; Host authorization boundary unchanged. |
| P1–P6 | Implemented | I5 reads snapshots; I6 consumes explicit typed target snapshots. |
| P7 Proposal Inbox | Implemented | I6 does not submit to or mutate the inbox. |
| P8 Host Integration | Implemented | No automatic I6 Host dispatch or application. |
| P9 Evaluation | Implemented | Existing synthetic evaluation remains available. |
| P10 Persistence | Implemented | I6 proposals are ephemeral; no persistence added. |
| P11 Concurrency | Implemented | RegulationEngine is pure and does not retain mutable run state. |
| P12 Research | Completed | No empirical psychological validation claim. |
| P13 Authorization | Implemented | Proposal generation cannot grant capabilities or invoke handlers. |
| I1–I5 | Implemented | Preserved. |
| I6 Regulation Engine | Implemented | Deterministic proposal-only policy engine with exact revision, operation-specific parameters, TTL, evidence gates and bounded reassessment. |
| I7 OperationalNeed | Pending | Typed needs and explicit metric providers. |
| I8 Host integration | Pending | Optional events, allowlisted persistence and Host-mediated application protocol. |

## I6 boundary

The engine accepts only RegulationTargetSnapshot and RegulationPolicy. It returns RegulationRunResult; it has no apply/execute/dispatch API. BOUND and DECAY_TO_BASELINE contain only constrained numeric/configuration references. ABSTAIN and HOLD have no parameters. REQUEST_REASSESSMENT requires fresh event references, suppresses previously processed events and spends a supplied budget. The Host must independently verify target ownership, expected revision, limits, expiry and authorization.
