# HEA v1.16.0 — Integration Matrix

**Release:** 1.16.0 — EFES P10 Persistence and Lifecycle Management  
**Runtime status:** P0–P9 remain unchanged; P10 adds optional encrypted state snapshots and Host recovery for the proposal inbox.

| Component | State | Notes |
|---|---|---|
| P0 Contracts | Implemented | Typed evidence, schema and provenance contracts. |
| P1 Appraisal Engine | Implemented | Structured appraisal and UNKNOWN propagation. |
| P2 Emotion Episode | Implemented | Immutable episode lifecycle. |
| P3 Emotion Graph | Implemented | Bounded graph with typed relations. |
| P4 Core Affect / Mood | Implemented | Explicitly configured dimensional dynamics. |
| P5 Motivational Tendencies | Implemented | Non-executable tendencies with TTL. |
| P6 Arbitration | Implemented | Deterministic policy arbitration. |
| P7 Proposal Inbox | Implemented | Bounded review inbox; RAM-only unless P10 persistence is explicitly enabled. |
| P8 Host Integration | Implemented | Host lifecycle and reviewer bearer credentials. |
| P9 Synthetic Evaluation | Implemented | Repeatability, UNKNOWN, graph immutability, mood stability, ablation, TTL and review-only checks. |
| P10 Persistence | Implemented | Encrypted allowlisted snapshots, versioned envelopes, retention, deletion, expiry, explicit legacy migration, atomic upserts and proposal inbox recovery. |
| Automatic restoration of core affect, mood, graph and legacy state into managers | Not implemented | Adapters can load/save these snapshots; application code owns their restoration. |
| Multi-Host inbox merge | Not implemented | Use one Host owner per inbox/database. SQLite serializes writes but does not merge independent in-memory snapshots. |
| Empirical psychological validation | Not performed | Synthetic software tests are not human-subject evidence. |
| Automated calibration/learning | Not implemented | Weights and time constants remain explicit engineering configuration. |
| External reviewer identity provider | Not implemented | Bearer-token authentication only; application authenticates its account. |
| ACP/action execution | Not implemented | Review status cannot cause execution. |

## P10 storage contract

- Existing AES-256-GCM/Argon2id EncryptedMemoryStore is reused; no second cryptographic subsystem is introduced.
- State kinds are allowlisted explicitly and encoded in authenticated encrypted envelopes.
- First writes use HMAC-derived opaque record IDs; SQLite BEGIN IMMEDIATE makes the check-and-write operation atomic across connections.
- Existing pre-release P10 record IDs are preserved when updating already-saved snapshots.
- Reviewer bearer credentials, capability IDs, token digests, transcripts, prompts, raw observations and arbitrary LLM output are excluded.
- Persistence remains disabled by default.

## Verification outputs

- Focused persistence tests: tests/test_efes_persistence.py.
- Memory-store tests: tests/test_memory.py.
- Full verification report: docs/VERIFICATION-v1.16.md.
