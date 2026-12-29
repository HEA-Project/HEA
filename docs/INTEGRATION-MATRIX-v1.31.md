# HEA 1.31.0 — EFES I11 Integration Matrix

**Baseline:** HEA 1.30.0
**Increment:** I11 — Emotion Episode Component Enrichment
**Status:** Implemented; optional caller-driven composition

| Component | Input | Output/role in I11 | Authority and limits |
|---|---|---|---|
| AppraisalEngine | Typed AffectiveEvent and registered evaluators | Existing AppraisalRunResult / AppraisalProfile; optional 16-dimension extended schema | Base 10-dimension default is unchanged; six extension fields are optional and source-declared |
| EmotionProfileEngine | AppraisalProfile, event_type, versioned catalogue | Existing ProfileMatch results | Multiple matches remain independent |
| EpisodeManager | AppraisalRunResult, ProfileMatch values | Bounded immutable EmotionEpisode snapshots | Atomic in-memory manager; I11 accepts optional keyword-only sources |
| ProfileDefinition | Exact profile ID/version and catalogue entry | Declarative profile_template CONTEXT component | JSON data only; no expression execution |
| CoreAffectProjector | AppraisalProfile plus explicit projection config | Optional CoreAffectState | Separate valence/arousal; UNKNOWN preserved |
| MoodDynamics | Prior MoodState, CoreAffectState and explicit times | Optional MoodState background component | Caller-driven; no timer or human duration constants |
| MotivationalEngine | AppraisalProfile, deterministic candidate episode, explicit rules | Optional MotivationalTendency components | Non-executable proposals; exact episode binding |
| AffectiveRepresentationBuilder | Validated references to EFES state | Existing derived read-only representation | Not a source of truth; no mutation |
| RegulationEngine | Snapshot, policy and budget | Existing RegulationProposal results | No direct Host mutation or action execution |
| SentimentEngine | Structured evidence and registered non-personal target | Existing SentimentDisposition revision/trace | No personal targets, relationship inference or conversation ingestion |
| LM / VisionService | Not consumed by I11 | No I11 output | Later integration only; explicit capture and perceptual observation boundary |
| P10 persistence / I8 Host adapter | Not changed by I11 | No new persisted state kind or Host event | Existing persistence opt-in and allowlists remain unchanged |

## Composition order

1. The caller creates a typed event and evaluates it with the existing AppraisalEngine.
2. The caller obtains zero or more ProfileMatch results from EmotionProfileEngine.
3. CoreAffectProjector and MoodDynamics may be called explicitly with their already validated snapshots.
4. If the caller intends to attach motivational tendencies, it obtains the stable episode ID through EpisodeManager.episode_id_for_match(), builds a temporary candidate snapshot, and evaluates MotivationalEngine rules.
5. The caller commits the batch through EpisodeManager, supplying the exact ProfileDefinition catalogue and only the optional snapshots intended for attachment.
6. The manager validates event/profile/version identity, event type, chronology, tendency TTL and component bounds; then it commits staged immutable snapshots atomically.
7. AffectiveRepresentationBuilder can later consume validated references through its pre-existing read-only interface.

## Invariants

- I11 does not call LM or VisionService and does not capture the desktop.
- No face, voice, image or cursor pattern is converted directly into an emotional label.
- Profile templates and tendency proposals are stored as metadata, never executed.
- UNKNOWN and INFERRED are preserved; no confidence is calibrated by this increment.
- I12 adds an opt-in extended appraisal schema; its six new fields are source-declared optional inputs, not human measurements.
- Mixed profile matches can continue to produce parallel episodes.
- A repeated appraisal identity with different context fingerprint fails closed with an idempotency conflict.
- Existing P2 64-component limit, EpisodeManager capacities and process-local lock continue to apply.
- Original two-positional-argument calls remain supported and retain legacy component composition.
- No new dependency, persistence format, Host capability or external action is introduced.

## Not validated by this matrix

The integration tests demonstrate software contract compatibility and deterministic data composition. They do not validate psychological accuracy, human affect recognition, subjective experience or consciousness.
