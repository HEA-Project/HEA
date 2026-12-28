# HEA v1.23.0 — Integration Matrix

**Release:** 1.23.0 — EFES I4 SentimentDisposition
**Runtime status:** I1–I4 implemented as separate functional increments; existing P0–P13 implementation boundaries remain intact.

| Component | State | Notes |
|---|---|---|
| P0 Contracts | Implemented | EvidenceStatus, provenance and opaque identifiers reused. |
| P1 Appraisal Engine | Implemented | I4 does not ingest AppraisalProfile as implicit sentiment evidence; caller supplies structured SentimentEvidence. |
| P2 Emotion Episode | Implemented | I3 episode lifecycle unchanged. |
| P3 Emotion Graph | Implemented | No automatic disposition-to-graph relationship. |
| P4 Core Affect / Mood | Implemented | No affect or mood algorithm changes. |
| P5 Motivational Tendencies | Implemented | Existing ConditionOperator API preserved. |
| P6 Arbitration | Implemented | Unchanged. |
| P7 Proposal Inbox | Implemented | Unchanged. |
| P8 Host Integration | Implemented | No I4 Host registration or runtime integration. |
| P9 Synthetic Evaluation | Implemented | Existing nine-scenario P9 suite remains available. |
| P10 Persistence | Implemented | I4 adds a separate SENTIMENT_DISPOSITIONS kind; opt-in only, encrypted adapter reused. |
| P11 Concurrency | Implemented | I4 store uses a local re-entrant lock and commits staged snapshots; no distributed coordination. |
| P12 Scientific Review | Completed | Research/evaluation protocol; no Tier C human validation claim. |
| P13 Authorization Boundary | Implemented | Host-owned authorization remains unchanged. |
| I1 Profile contracts | Implemented | Versioned ProfileDefinition/ProfileMatch and strict validators. |
| I2 Profile matching engine | Implemented | Deterministic structured appraisal evaluation and multiple matches. |
| I3 EpisodeManager | Implemented | Bounded, in-memory lifecycle, idempotency, stale-update and concurrency protection. |
| I4 SentimentDisposition | Implemented | Explicit non-personal targets, structured evidence, policy-driven stance, immutable revisions and optional P10 encrypted snapshot. |
| I5 AffectiveRepresentation | Not implemented | Next increment: read-only, reference-based integrated snapshot. |
| I6 Regulation Engine | Not implemented | Future proposal-only regulator. |
| I7 OperationalNeed | Not implemented | Future typed operational needs and providers. |
| I8 Host integration | Not implemented | Future opt-in events and allowlisted persistence integration. |
| Raw conversation / prompt sentiment classification | Not implemented | I4 receives structured evidence only; no mention-frequency inference. |
| Personal/relationship disposition targets | Prohibited in v1 | Registry and contracts reject known personal/account/relationship namespaces; caller must validate the semantic target before registration. |
| Psychological calibration / human validation | Not performed | Synthetic software tests are not empirical validation. |

## I4 implementation artifacts

- `src/hea/efes/core/sentiment.py` — I4 target registry, evidence/policy/disposition contracts, engine and store.
- `src/hea/efes/persistence.py` — P10 explicit SENTIMENT_DISPOSITIONS state kind and serialization dispatch; encrypted-memory implementation reused.
- `src/hea/efes/core/__init__.py` — core public exports.
- `src/hea/efes/__init__.py` — top-level public exports.
- `tests/test_efes_sentiment.py` — contract, engine, revision and in-memory store tests.
- `tests/test_efes_sentiment_persistence.py` — encrypted P10 integration tests.
- `docs/EFES-SENTIMENT-DISPOSITION.md` — API and scope reference.
- `docs/VERIFICATION-v1.23.md` — build, regression and limitation evidence.

## Integration boundary

I4 only accepts targets explicitly registered by the application as non-personal objects. Its evidence type has event references, structured direction/weight, evidence status, timestamp and provenance; it has no free-text field. A registered target must be checked semantically by its owner; an opaque identifier parser is not a general-purpose people/entity classifier.

SentimentEngine proposes an immutable revision; SentimentStore performs the explicit append/retract/expire/export/delete operation. Valence and importance are emitted only when policy enables them. Confidence remains unset; there is no psychological calibration.

P10 persistence remains disabled unless the caller constructs the existing EFESStatePersistence adapter with SENTIMENT_DISPOSITIONS explicitly included in its allowlist. The state is serialized as one bounded aggregate snapshot encrypted by EncryptedMemoryStore. No second crypto subsystem, auto-migration, Host registration, background timer, LLM, memory text ingestion, graph mutation, capability grant or action execution was added.
