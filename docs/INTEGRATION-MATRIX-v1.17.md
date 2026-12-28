# HEA v1.17.0 — Integration Matrix

**Release:** 1.17.0 — EFES P11 Concurrency and Stress Verification
**Runtime status:** P0–P10 remain implemented; P11 hardens in-process concurrency and adds a repeatable stress runner.

| Component | State | Notes |
|---|---|---|
| P0 Contracts | Implemented | Typed evidence, schema and provenance contracts. |
| P1 Appraisal Engine | Implemented | Structured appraisal and UNKNOWN propagation. |
| P2 Emotion Episode | Implemented | Immutable episode lifecycle. |
| P3 Emotion Graph | Implemented | Immutable graph revisions with typed relations. |
| P4 Core Affect / Mood | Implemented | Explicitly configured state dynamics and immutable mood snapshots. |
| P5 Motivational Tendencies | Implemented | Non-executable tendencies with TTL. |
| P6 Arbitration | Implemented | Deterministic policy arbitration. |
| P7 Proposal Inbox | Implemented | Thread-safe deduplication, capacity, review, expiry, snapshot and restore. |
| P8 Host Integration | Implemented | Serialized async lifecycle/mutations and synchronized reviewer grants. |
| P9 Synthetic Evaluation | Implemented | Nine repeatable software-invariant scenarios. |
| P10 Persistence | Implemented | Encrypted allowlisted snapshots, atomic upserts and credential-free inbox recovery. |
| P11 Concurrency | Implemented | Thread-safe inbox, Host, legacy AffectEngine/persistence; reproducible stress runner. |
| Multi-Host inbox merge | Not implemented | Multiple Host instances do not merge separate in-memory inbox snapshots. |
| Distributed locks/leader election | Not implemented | Use one Host owner per inbox/database. |
| Process isolation for untrusted modules | Not implemented | In-process locks are not a security sandbox. |
| Empirical psychological validation | Not performed | Synthetic software tests are not human-subject evidence. |
| Automated calibration/learning | Not implemented | Weights/time constants remain explicit engineering configuration. |
| ACP/action execution | Not implemented | Review status cannot cause execution. |

## P11 stress tooling

- Runner: scripts/stress_efes.py
- Regression suite: tests/test_efes_concurrency.py
- Host regressions: tests/test_efes_host.py
- Persistence/Host regressions: tests/test_efes_persistence.py
- Report: logs/efes-stress-v1.17.json

Stress scenarios include duplicate submission, capacity contention, competing review transitions, snapshot/read consistency and multi-connection encrypted persistence.

## Boundaries

P11 guarantees serialization only for shared objects inside one process and atomic storage updates through SQLite. It does not merge the independent inboxes of two Host instances. Run one Host owner per inbox/database until a future release defines a distributed ownership protocol.
