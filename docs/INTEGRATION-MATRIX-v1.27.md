# HEA v1.27.0 — Integration Matrix

**Release:** 1.27.0 — I8 Host Integration  
**Runtime status:** P0–P13 and I1–I8 implemented as independently testable components.

| Component | State | Notes |
|---|---|---|
| P0–P13 | Implemented baseline | Existing contracts, execution boundary, audit, lifecycle and ACP preserved. |
| P1–P6 | Implemented | Typed appraisal, episodes, graph, affect, motivation and arbitration. |
| P7–P8 | Implemented | Separate review-only motivational proposal inbox and Host adapter. |
| P9 | Implemented | Synthetic evaluation runner; not a psychological validation study. |
| P10 | Implemented | Existing encrypted persistence extended with I5–I7 kinds; opt-in and allowlisted. |
| P11 | Implemented | Existing synchronization and transactional boundaries reused. |
| P12 | Completed | Scientific review baseline; no human-subject validity claim. |
| P13 | Implemented | Host-owned exact-request execution authorization unchanged. |
| I1–I4 | Implemented | Profile contracts/engine, episode manager and SentimentDisposition. |
| I5 | Implemented | Read-only AffectiveRepresentation. |
| I6 | Implemented | Deterministic proposal-only RegulationEngine. |
| I7 | Implemented | Typed metric providers and OperationalNeed scheduler signals. |
| I8 | Implemented | Optional Host lifecycle adapter, metadata-only events, P10 restore/write-through and HEARuntime facade. |

## I8 flow

1. The embedding application explicitly registers `efes.integration` before Host startup.
2. The Host starts the adapter through ModuleManager.
3. The adapter restores only allowlisted I5–I7 snapshots from P10.
4. The application submits typed I5/I6/I7 results through Host or HEARuntime.
5. The adapter validates type, serializes via P10 when allowed and commits encrypted state.
6. It updates the in-memory latest snapshot and publishes a metadata-only INTERNAL event.
7. Duplicate identical submissions are idempotent. Old restored snapshots do not replay events.

## Persistence policy

Three new P10 kinds are available: `AFFECTIVE_REPRESENTATION`, `REGULATION_RESULT` and `OPERATIONAL_NEEDS`. Each must be individually allowlisted. A partial allowlist persists only those kinds; other results remain ephemeral. P10 continues to use the existing AES-256-GCM/Argon2id encrypted memory store and versioned envelope.

## Safety boundary

I8 does not apply RegulationProposal, execute OperationalNeed, start tasks, reserve memory/CPU/storage, invoke ACP, call external handlers, collect host telemetry or create autonomous background loops. P13 remains a separate approval/execution subsystem.
