# HEA v1.22.0 — Integration Matrix

**Release:** 1.22.0 — EFES I3 Bounded Episode Manager
**Runtime status:** P0–P13 retain their prior implementation scope; I1, I2 and I3 are implemented as separate functional increments.

| Component | State | Notes |
|---|---|---|
| P0 Contracts | Implemented | Existing event, appraisal, evidence and provenance contracts preserved. |
| P1 Appraisal Engine | Implemented | AppraisalRunResult is the manager input; existing schema unchanged. |
| P2 Emotion Episode | Implemented | Existing immutable EmotionEpisode and terminal transitions are reused without schema changes. |
| P3 Emotion Graph | Implemented | Existing 128-total / 64-active limits define I3 defaults; no automatic graph mutation. |
| P4 Core Affect / Mood | Implemented | No affect or mood algorithm changes. |
| P5 Motivational Tendencies | Implemented | Existing ConditionOperator public API preserved. |
| P6 Arbitration | Implemented | Unchanged. |
| P7 Proposal Inbox | Implemented | Unchanged. |
| P8 Host Integration | Implemented | No EpisodeManager Host registration or runtime integration. |
| P9 Synthetic Evaluation | Implemented | Existing nine-scenario P9 suite remains available. |
| P10 Persistence | Implemented | I3 episode manager is in-memory only; no new persistence. |
| P11 Concurrency | Implemented | I3 uses a local re-entrant lock and staged atomic batch commits; no distributed coordination. |
| P12 Scientific Review | Completed | Research/evaluation protocol; no Tier C human validation claim. |
| P13 Authorization Boundary | Implemented | Host-owned authorization remains unchanged. |
| I1 Profile contracts | Implemented | Immutable ProfileDefinition, ProfileCondition, EvidencePolicy, ConditionEvaluation, ProfileMatch and validators. |
| I2 Profile matching engine | Implemented | Deterministic appraisal evaluation, multiple matches, UNKNOWN/evidence policy, bounded provenance and scale checks. |
| I3 EpisodeManager | Implemented | Bounded in-memory lifecycle, deterministic IDs, idempotency, parallel profiles, supersession, resolution and stale-update protection. |
| I4 SentimentDisposition | Not implemented | Next increment. |
| I5 AffectiveRepresentation | Not implemented | Future read-only derived snapshot. |
| I6 Regulation Engine | Not implemented | Future proposal-only regulator. |
| I7 OperationalNeed | Not implemented | Future typed operational needs and providers. |
| I8 Host integration | Not implemented | Future opt-in events and allowlisted persistence integration. |
| Emotion recognition from raw conversations | Not implemented | No raw prompt/transcript ingestion or free-text classifier. |
| Psychological calibration / human validation | Not performed | Synthetic software tests are not empirical validation. |

## I3 implementation artifacts

- `src/hea/efes/core/episode_manager.py` — bounded, thread-safe episode lifecycle manager.
- `src/hea/efes/core/episodes.py` — existing P2 immutable episode contracts, reused unchanged.
- `src/hea/efes/core/graph.py` — existing P3 capacity constants, reused for default manager bounds.
- `src/hea/efes/core/__init__.py` — core exports.
- `src/hea/efes/__init__.py` — public API exports.
- `tests/test_efes_episode_manager.py` — dedicated I3 suite including I2-to-I3 integration.
- `docs/EFES-EPISODE-MANAGER.md` — API, lifecycle and bounds reference.
- `docs/VERIFICATION-v1.22.md` — build, regression and scope evidence.

## Lifecycle and integration boundary

I3 accepts an `AppraisalRunResult` and a bounded tuple/list of matching `ProfileMatch` objects. It verifies that event_id and appraisal_profile_id agree before state mutation. The active index is keyed by event/profile/version; processed appraisal identity additionally includes appraisal_profile_id.

A new MATCH opens an episode; a newer MATCH for the same active identity supersedes the old snapshot and opens a new one; a newer NO_MATCH resolves the active snapshot; INDETERMINATE never closes an episode. Exact retries reuse the current stored snapshot. Older/non-monotonic appraisals and conflicting replays are rejected.

Each batch stages changes in local copies under a re-entrant lock and publishes them only after all checks pass. Defaults are 128 retained episodes, 64 active episodes and 1,024 processed-match records. History is never evicted automatically. I3 is process-local and in-memory; it does not create timers, persist state, update EmotionGraph automatically, register with Host, access LLM/memory, grant capabilities or execute actions.
