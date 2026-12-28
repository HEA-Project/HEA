# HEA v1.20.0 — Integration Matrix

**Release:** 1.20.0 — EFES I1 Profile Contracts  
**Runtime status:** P0–P13 remain implemented at their prior scope; I1 adds profile contracts only.

| Component | State | Notes |
|---|---|---|
| P0 Contracts | Implemented | Existing event, appraisal, evidence and provenance contracts preserved. |
| P1 Appraisal Engine | Implemented | No changes to evaluators or AppraisalProfile. |
| P2 Emotion Episode | Implemented | No episode lifecycle changes. |
| P3 Emotion Graph | Implemented | No graph changes. |
| P4 Core Affect / Mood | Implemented | No affect or mood algorithm changes. |
| P5 Motivational Tendencies | Implemented | Original ConditionOperator public API preserved. |
| P6 Arbitration | Implemented | Unchanged. |
| P7 Proposal Inbox | Implemented | Unchanged. |
| P8 Host Integration | Implemented | Unchanged. |
| P9 Synthetic Evaluation | Implemented | Prior nine scenarios remain available. |
| P10 Persistence | Implemented | No new profile persistence; existing allowlist remains unchanged. |
| P11 Concurrency | Implemented | No new concurrent state or workers. |
| P12 Scientific Review | Completed | Research and evaluation protocol; no Tier C validation. |
| P13 Authorization Boundary | Implemented | Host-owned authorization remains unchanged. |
| I1 Profile contracts | Implemented | ProfileDefinition, ProfileCondition, EvidencePolicy, ConditionEvaluation, ProfileMatch, strict serializers and validators. |
| I2 Profile matching engine | Not implemented | Next increment; deterministic evaluation only. |
| I3 Episode Manager | Not implemented | Future idempotent episode lifecycle manager. |
| I4 SentimentDisposition | Not implemented | Future non-personal object dispositions in v1. |
| I5 AffectiveRepresentation | Not implemented | Future read-only derived snapshot. |
| I6 Regulation Engine | Not implemented | Future proposal-only regulator. |
| I7 OperationalNeed | Not implemented | Future typed operational needs and providers. |
| I8 Host integration | Not implemented | Future opt-in events and allowlisted persistence integration. |
| Emotion recognition from raw conversations | Not implemented | No raw prompt/transcript ingestion in I1. |
| Psychological calibration / human validation | Not performed | No empirical validity claim. |

## I1 implementation artifacts

- src/hea/efes/core/profiles.py — declarative, immutable profile and match contracts.
- src/hea/efes/core/__init__.py — core exports.
- src/hea/efes/__init__.py — public exports, preserving P5 ConditionOperator.
- tests/test_efes_profiles.py — dedicated synthetic contract suite.
- docs/EFES-PROFILES.md — contract reference.
- docs/VERIFICATION-v1.20.md — verification evidence and limitations.

## Integration boundary

I1 does not register an engine with Host, add a background task, access memory, load an LLM, add dependencies, or modify efes-affect-v1. Profile definitions are data-only and contain no executable predicates. All existing P0–P13 APIs and persistence formats remain compatible.

I2 is the next implementation increment.
