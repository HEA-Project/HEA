# HEA v1.21.0 — Integration Matrix

**Release:** 1.21.0 — EFES I2 Deterministic Emotion Profile Engine
**Runtime status:** P0–P13 retain their prior implementation scope; I1 contracts and I2 matching are now implemented.

| Component | State | Notes |
|---|---|---|
| P0 Contracts | Implemented | Existing event, appraisal, evidence and provenance contracts preserved. |
| P1 Appraisal Engine | Implemented | AppraisalProfile v1 unchanged; caller supplies event_type to I2. |
| P2 Emotion Episode | Implemented | Existing episode contracts unchanged; I2 does not create episodes. |
| P3 Emotion Graph | Implemented | No graph changes. |
| P4 Core Affect / Mood | Implemented | No affect or mood algorithm changes. |
| P5 Motivational Tendencies | Implemented | Original ConditionOperator public API preserved. |
| P6 Arbitration | Implemented | Unchanged. |
| P7 Proposal Inbox | Implemented | Unchanged. |
| P8 Host Integration | Implemented | No I2 Host registration or runtime integration. |
| P9 Synthetic Evaluation | Implemented | Existing nine-scenario P9 suite remains available. |
| P10 Persistence | Implemented | No profile matching persistence; existing allowlist unchanged. |
| P11 Concurrency | Implemented | I2 has no shared mutable state or background workers. |
| P12 Scientific Review | Completed | Research/evaluation protocol; no Tier C human validation claim. |
| P13 Authorization Boundary | Implemented | Host-owned authorization remains unchanged. |
| I1 Profile contracts | Implemented | Immutable ProfileDefinition, ProfileCondition, EvidencePolicy, ConditionEvaluation, ProfileMatch, strict serializers and validators. |
| I2 Profile matching engine | Implemented | Deterministic structured appraisal evaluation, multi-match output, UNKNOWN/evidence policy, bounded provenance and scale checks. |
| I3 Episode Manager | Not implemented | Next increment: idempotent episode lifecycle. |
| I4 SentimentDisposition | Not implemented | Future non-personal object dispositions in v1. |
| I5 AffectiveRepresentation | Not implemented | Future read-only derived snapshot. |
| I6 Regulation Engine | Not implemented | Future proposal-only regulator. |
| I7 OperationalNeed | Not implemented | Future typed operational needs and providers. |
| I8 Host integration | Not implemented | Future opt-in events and allowlisted persistence integration. |
| Emotion recognition from raw conversations | Not implemented | No raw prompt/transcript ingestion or free-text classifier. |
| Psychological calibration / human validation | Not performed | Synthetic software tests are not empirical validation. |

## I2 implementation artifacts

- `src/hea/efes/core/profile_engine.py` — deterministic EmotionProfileEngine.
- `src/hea/efes/core/profiles.py` — I1 declarative profile and result contracts.
- `src/hea/efes/core/__init__.py` — core exports.
- `src/hea/efes/__init__.py` — public exports; P5 ConditionOperator remains intact.
- `tests/test_efes_profile_engine.py` — dedicated I2 synthetic suite.
- `docs/EFES-PROFILE-ENGINE.md` — public API and behavior reference.
- `docs/VERIFICATION-v1.21.md` — build, regression and scope evidence.

## Integration boundary

I2 is a pure evaluation component. It receives an immutable AppraisalProfile and the explicit event_type supplied by the caller; it does not fetch or inspect the original AffectiveEvent. Only enabled profiles declaring that event type are evaluated. Each is independent, so multiple MATCH results can coexist and no ranking/winner is chosen.

I2 does not instantiate component templates, create/transition episodes, access Host or LLM services, read or write memory, register background tasks, perform persistence, grant capabilities or execute actions. No new runtime dependency was added. Existing P0–P13 APIs, P5 ConditionOperator and persisted formats remain compatible.
