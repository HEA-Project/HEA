# HEA change log

## Unreleased
- Removed EFES chat-style prompt injection and its CLI toggles. EFES state remains available for numerical avatar mapping; TTS has no affect modulation yet.

## 1.33.1 — Fine-C4 Teacher A enum disambiguation and resumable repair
- Split the top-level `termination.reason` enum from per-step `decision.reason_codes` in a versioned Teacher A prompt v0.2.1; `goal_progress` is explicitly prohibited as a termination reason.
- Added one bounded candidate repair attempt when schema or semantic validation rejects a generated object; validation remains strict and invalid candidates are never checkpointed.
- Added exact compatibility migration for the published FC4-03 v1.32.2 checkpoint manifest. Previously validated candidates keep their original `generator-v0.2` provenance while new candidates record `generator-v0.2.1`; unrelated manifest changes still fail closed.
- Updated the paired Colab notebook and source bundle to v1.33.1 while preserving the existing Google Drive dataset path, so checkpointed work can resume without regenerating valid candidates.
- Added synthetic tests for the enum collision, targeted repair, exact legacy manifest recognition and provenance-preserving checkpoint migration.

## 1.33.0 — EFES chat presentation integration and project consolidation
- Added a deterministic, presentation-only EFES style adapter for chat; it changes detail, tone and structure only and explicitly cannot modify safety rules, permissions, authorization, tools or actions.
- Connected the integrated runtime chat to a read-only provider of the current EFES affect vector. The adapter remains disabled by default and can be toggled with `--efes-style`, `/efes on` and `/efes off`.
- Added `hea-efes-demo`, a synthetic end-to-end demonstration of event → appraisal → state → style instruction → response preview; it does not claim to invoke an LLM.
- Added automated tests for distinct-state prompt differences, default-off behavior, toggle behavior and security-boundary wording.
- Added GitHub Actions CI for compilation and the complete unittest suite, including declared Pillow and jsonschema test dependencies.
- Replaced the stale README with installation, capabilities, maturity and limitation documentation; historical release notes remain in CHANGELOG.md.
- Marked unintegrated LM/LRMM/vision/avatar and advanced EFES pipelines as opt-in/experimental where appropriate; no new EFES subsystem was introduced.

## 1.32.1 — Crash-safe Fine-C4 candidate generation and resume
- Changed Fine-C4 Teacher A generation to atomically persist each schema-valid candidate before starting the next scenario.
- Added a hash-pinned generation manifest covering the scenario catalog, episode schema, teacher prompt, model revision and generation profile.
- Added fail-closed --resume validation, duplicate prevention and skip logic; completed runs exit without loading the model.
- Added clearer scenario-specific failure context while preserving all previously checkpointed candidates.
- Updated the Colab notebook to resume automatically and adopt the prior one-scenario smoke candidate from the current runtime after strict provenance and schema validation.
- Added synthetic tests for checkpoint writing, resume without model loading, and modified-candidate rejection.

## 1.32.0 — Explicit LM → VisionService → EFES Perception Bridge (I13)
- Added desktop.efes_bridge v1.0.0 as a caller-driven one-shot composition of an assigned LM capture, the existing VisionService and EFES.
- Added strict hea.workspace-observation.v1 JSON parsing, six allowlisted UI-indicator signal kinds, normalized bounding regions, a 16-signal limit, duplicate-key rejection and fail-closed handling of malformed or free-form model output.
- Added typed INFERRED perceptual observations and one provenance-bound AffectiveEvent/AppraisalRunResult per accepted visual signal.
- Added explicit WorkspaceSignalRule mappings from UI indicator kinds to event types and caller-owned appraisal values; missing dimensions remain UNKNOWN.
- Added optional EmotionProfileEngine matching and EpisodeManager commits that require an explicitly supplied profile catalogue.
- Preserved LM frame hashes, dimensions, capture duration and applied privacy-mask identifiers without retaining screenshot bytes or VLM prose in public results.
- Restricted the default bridge to the loopback-only LlamaCppVisionBackend; custom backends require an explicit caller opt-in. Kept LM capture explicit, assigned-area limited, rate-limited and in-memory; no background polling, OCR, personal emotion inference, avatar action, memory persistence or remote vision transport was added.
- Added synthetic pipeline tests for successful event-to-episode processing, invalid JSON, privacy lineage, uncertainty and permission boundaries.

## 1.31.0 — EFES Emotion Episode Enrichment and Extended Appraisal (I11–I12)
- Added typed, immutable episode component materialization for exact versioned profile templates, CoreAffectState axes, background MoodState snapshots and MotivationalTendency proposals.
- Added exact profile/version/event-type checks, temporal validation, deterministic component IDs and source-provenance preservation.
- Added bounded attachment of up to 16 motivational tendencies per episode; all components remain subject to the existing P2 count and JSON-size limits.
- Added context-sensitive idempotency fingerprints; replaying an identity with a changed profile or attached state now raises an idempotency conflict.
- Added EpisodeManager.episode_id_for_match() so caller-driven motivation evaluation can bind proposals to the exact deterministic episode identity before the atomic episode commit.
- Added opt-in efes.appraisal.extended v1 with six optional dimensions: pleasantness estimate, urgency, outcome importance, goal value, social-norm relevance and responsibility attribution.
- Kept efes.appraisal.default v1 unchanged; absent extension observations remain UNKNOWN.
- Kept templates declarative and non-executable; no automatic emotion inference, LM capture, persistence, Host action or background processing was added.
- Preserved the original EpisodeManager two-argument call shape and corrected the package-level version declaration.

## 1.30.0 — LM/LRMM instrumentation and EFES trace expansion
- Added per-area normalized privacy masks applied before LM frame encoding, plus frame content SHA-256, capture duration and applied-mask metadata.
- Added LRMM cursor-to-frame coordinate mapping, normalized coordinates, frame/sample time delta and explicitly enabled bounded history summaries.
- Preserved privacy metadata when annotating frames and suppresses cursor overlays inside LM-masked regions; LRMM history is cleared on module shutdown.
- Added deterministic modulator-pipeline fingerprints, one-based stage indices, outcome classification, reason-coded abstentions and profile-chain validation.
- Added reason-coded sentiment evidence exclusions for evidence-window and allowed-status filtering, preserving concurrent exclusion causes.
- Added synthetic tests for privacy masking, cursor mapping/history, pipeline fingerprints and sentiment exclusion explanations.
- No real desktop screenshot, autonomous cursor polling, click/keyboard injection, persistence, or psychological-validity claim was added.


## 1.29.0 — EFES Context Modulators, Sentiment Trace, LM and LRMM
- Added explicit structured numeric appraisal context modulation and a bounded ordered modulator pipeline.
- Added metadata-only sentiment evaluation traces.
- Added caller-driven LM screenshot capture, assigned-area LRMM cursor observation and optional bounded cursor movement.
- Added in-memory VisionService image-byte analysis and dependency-ordered desktop module registration.


## [1.28.0] — 2026-12-28

### Added
- Fine-C4 behavioral dataset validation, review provenance checks, grouped train/validation/test splitting and decision/action-only SFT dataset builder.
- Colab T4 QLoRA training script and notebook for Llama 3.1 8B Base using NF4 and PEFT LoRA.
- GGUF export wrapper for a Q4_0 base paired with a GGUF F16 LoRA adapter.
- Loopback llama.cpp raw-completion backend for base causal language models.
- HEA autonomy decision context/controller returning validated, non-executable decision proposals.

### Notes
- Fine-C4 provider selection, actual teacher-generated dataset, Colab training, GGUF export and real-model evaluation remain pending external eligibility review and execution.
- GitHub Models is retired; no API account or provider key is configured.
- No complete autonomous scheduler loop or free-will claim is introduced by this release.

## 1.27.0 — HEA I8 Host Integration
- Added the lifecycle-managed `efes.integration` Host adapter and opt-in HEARuntime facade for I5 AffectiveRepresentation, I6 RegulationRunResult and I7 OperationalNeedRunResult.
- Added metadata-only INTERNAL event contracts for representation updates, regulation proposal summaries and operational-need summaries.
- Extended the existing P10 encrypted-state allowlist with AFFECTIVE_REPRESENTATION, REGULATION_RESULT and OPERATIONAL_NEEDS; serialization uses the existing AES-256-GCM/Argon2id store and strict versioned state contracts.
- Added startup restoration, explicit per-kind persistence, idempotent duplicate submissions, fail-closed restore, persistence-before-acceptance and best-effort event delivery receipts.
- Added 31 I8 Host/runtime integration tests covering restart recovery, allowlists, metadata-only events, duplicate submissions and persistence/event failures.
- I8 does not approve or apply RegulationProposal, execute OperationalNeed, create ACP requests, collect OS telemetry, or start background jobs. Runtime integration and persistence remain opt-in.


## 1.26.0 — HEA I7 OperationalNeed
- Added versioned operational metric IDs, provider descriptors/registry, immutable samples and snapshots, typed policies and OperationalNeed results.
- Added explicit provider/metric approval metadata, fixed metric units/ranges, freshness checks and target namespace validation.
- Added scheduling needs for metric values below/above desired ranges and explicit UNKNOWN signals; INFERRED remains distinct and is opt-in.
- Added deterministic content-derived need identifiers, strict serialization, bounded results and 49 I7 tests.
- I7 does not collect telemetry, query the OS, reserve resources, schedule work, execute actions, model physiology, persist snapshots or call an LLM.


## 1.25.0 — EFES I6 Regulation Engine
- Added immutable RegulationDimensionSnapshot, RegulationTargetSnapshot, RegulationRule, RegulationPolicy, RegulationProposal and run/diagnostic contracts.
- Added deterministic policy evaluation for BOUND, DECAY_TO_BASELINE, ABSTAIN, REQUEST_REASSESSMENT and HOLD with operation-specific parameter schemas.
- Added stale/future target checks, strict UNKNOWN/INFERRED handling, exact target revision binding, TTLs and content-derived proposal identities.
- Added new-event and reassessment-budget gates; at most one reassessment proposal is emitted per evaluation.
- Added 42 I6 contract and engine tests. RegulationEngine only returns proposals; it does not apply them or invoke actions.
- No Host auto-registration, persistence, background tasks, LLM, external actions, dependencies or psychological-validity claim was added.


## 1.24.0 — EFES I5 AffectiveRepresentation
- Added a deterministic, read-only AffectiveRepresentation builder over explicit P1–P6/I4 source snapshots.
- Added bounded component references and metadata-only summaries for appraisal, active episodes, EmotionGraph, core affect, mood, active dispositions, current motivational tendencies and arbitration results.
- Added UTC timestamp checks, stale-source diagnostics, strict schema compatibility, UNKNOWN/INFERRED propagation and deep immutable summaries.
- Added content-derived snapshot identifiers and tamper-detecting serialization round trips.
- Added 25 I5 synthetic acceptance tests. No source module is mutated; no raw user text, prompts, transcripts or payloads are copied.
- No persistence, Host registration, LLM invocation, regulation, actions, dependencies or psychological-validity claim was added.


## 1.23.0 — EFES I4 SentimentDisposition
- Added immutable, versioned SentimentDisposition, NonPersonalTarget, structured SentimentEvidence and SentimentEvaluationPolicy contracts.
- Added SentimentEngine with evidence-window filtering, explicit contradiction policies, UNRESOLVED/AMBIVALENT distinction and policy-controlled valence/importance output.
- Added bounded SentimentStore with append-only revisions, optimistic concurrency, idempotent replay, explicit retraction/expiry, history export and deletion.
- Restricted targets to explicitly registered non-personal object references; personal/account/relationship namespaces and free-form unregistered targets are rejected.
- Added SENTIMENT_DISPOSITIONS as a separate opt-in P10 encrypted state kind, reusing EncryptedMemoryStore and the existing encryption envelope.
- Added 72 I4 contract/engine/store tests and 8 encrypted P10 integration tests.
- Persistence remains disabled unless the caller explicitly configures the P10 allowlist. No raw-text ingestion, person profiling, attachment model, Host/LLM integration, action execution, new dependency or psychological-validity claim was added.

## 1.22.0 — EFES I3 Bounded Episode Manager
- Added EpisodeManager to coordinate P2 EmotionEpisode snapshots with I2 ProfileMatch results.
- Added deterministic episode IDs, idempotent retries, parallel profile/version support, supersession, resolution and explicit terminal transitions.
- INDETERMINATE never closes an active episode; stale appraisal revisions are rejected.
- Added thread-safe staged batch commits, rollback on failure, bounded history/active/processed indexes and read-only history queries.
- Added 41 I3 synthetic tests, including end-to-end P1 → I2 → I3 and concurrent duplicate-delivery tests.
- I3 is in-memory and process-local. No persistence, automatic timers, automatic EmotionGraph mutation, Host/LLM/memory integration, action execution, new dependency or psychological-validity claim was added.

## 1.21.0 — EFES I2 Deterministic Emotion Profile Engine
- Released and verified the deterministic EmotionProfileEngine for evaluating I1 declarative ProfileDefinition contracts against structured AppraisalProfile input (the source module was already present in the tracked baseline).
- Added independent, deterministic ProfileMatch output for every enabled profile applicable to the explicit event_type; multiple matches are retained without winner selection.
- Implemented MATCH / NO_MATCH / INDETERMINATE aggregation, optional-condition isolation, evidence-policy enforcement, UNKNOWN propagation, provenance minimums and scale compatibility checks.
- Hardened per-dimension and aggregate source-reference limits; added stable match/correlation verification, reproducible timestamps and public engine/error API verification.
- Added 38 synthetic I2 tests and the EFES profile engine reference, integration matrix and verification report.
- No default emotion catalog, raw-text classifier, EpisodeManager, Host/LLM/memory/persistence integration, new dependency or psychological-validity claim was added. P0–P13 behavior and the P5 ConditionOperator API remain unchanged.

## 1.20.0 — EFES I1 Profile Contracts
- Added immutable, versioned ProfileDefinition / EmotionProfile contracts and declarative ProfileCondition operators.
- Added EvidencePolicy, ConditionEvaluation and ProfileMatch result contracts with strict schema validation, UTC timestamps, bounded JSON, deep immutability and provenance checks.
- Added catalog validation, duplicate profile-version rejection and MATCH / NO_MATCH / INDETERMINATE consistency rules.
- Exported the new public API while preserving P5's existing ConditionOperator name as ProfileConditionOperator for the new profile-specific enum.
- Added 68 synthetic I1 tests for serialization, validation, evidence semantics, provenance, limits, catalog behavior and public API compatibility.
- I1 is contracts-only: no profile matcher, emotion episode manager, Host/LLM/memory/persistence integration or calibrated emotion catalog was added.
- No new runtime dependencies were added; P0–P13 implementations and persisted formats remain unchanged.


## 1.19.0 — EFES P13 Host Authorization and Execution Boundary
- Added immutable, size-bounded JSON ExecutionRequest contracts with exact action/resource scope, expiry and canonical SHA-256 request binding.
- Added a Host-owned allowlist of fixed trusted handlers registered before startup and sealed when the Host starts; no shell, eval, subprocess or dynamic module loading is provided.
- Added explicit human-confirmation assertion from the trusted application layer, short-lived exact-scope capabilities, one-shot bearer approvals, revocation, expiry and shutdown cleanup.
- Made execution fail closed without a configured hash-chain audit log; audit records contain request identifiers/digests and metadata, never bearer tokens or payload content.
- Added HEA Host and Runtime APIs for pre-start handler registration, approval and dispatch of the exact approved request.
- Added 26 P13 regressions covering validation, immutable payloads, scope, audit failure, confirmation, request binding, replay, expiry, revocation, concurrent dispatch, handler failure and shutdown coordination.
- P12 research review completed: added source synthesis, four-dataset register and tiered evaluation protocol. No dataset was downloaded, no public-dataset benchmark was run and no human-subject validation was conducted.
- Limitations: application authentication/MFA/UI remain external; handlers are same-process trusted code without OS isolation; external side effects are at-most-once dispatch attempts, not exactly-once transactions; distributed replay prevention is not implemented.


## 1.18.0 — EFES P12 Scientific Research Review
- Completed a narrative review of appraisal, component-process, dimensional and overlapping-network approaches.
- Added a source-backed register of GoEmotions, EmoBank, MELD and IEMOCAP, including benchmark suitability and license/provenance cautions.
- Added a three-tier evaluation protocol separating software verification, computational behavior and empirical human-subject validation.
- No dataset was downloaded, no public benchmark was executed and no human-subject validation was conducted.
- This is a research/documentation milestone; it does not alter the EFES affect algorithms or calibrate their engineering parameters.

## 1.17.0 — EFES P11 Concurrency and Stress Verification
- Made ProposalInbox compound state operations thread-safe and linearizable for submissions, capacity checks, reviews, expiry, reads, snapshots and restores.
- Serialized Host adapter lifecycle and mutation workflows so inbox snapshot → mutation → encrypted checkpoint/rollback cannot interleave across concurrent async calls.
- Protected reviewer grant/revoke/prune operations and the credential registry with explicit lock ordering and retained the existing credential capacity.
- Made the legacy AffectEngine update/decay path and EncryptedMemoryAffectPersistence adapter thread-safe; first concurrent legacy writes converge on one keyed record while pre-P11 IDs remain compatible.
- Added multithreaded and async regression tests for deduplication, capacity contention, one-time review transitions, consistent snapshots, credential limits and concurrent Host persistence.
- Added scripts/stress_efes.py, a bounded local runner for duplicate submits, capacity pressure, competing reviews and independent SQLite persistence writers.
- Added 11 P11 concurrency regressions; verified 701 full-suite tests, 9/9 EFES evaluation scenarios and four stress scenarios (report: logs/efes-stress-v1.17.json).
- No distributed Host coordination, multi-Host inbox merge, OS isolation, ACP integration or action execution was introduced.

## Security hardening — included in HEA 1.16.0
- Raised the minimum supported cryptography version to 51.0.1 and the optional Pillow image dependency to 13.0.0, covering the security advisories confirmed for older releases.
- Added terminal-control and bidirectional-control escaping before rendering model output and runtime/chat errors.
- Changed speech subprocess output streams to DEVNULL; transcription results continue through bounded result files, avoiding unbounded in-memory stdout/stderr capture.
- Hardened encrypted-memory and audit-log file handling: reject group/world-writable parent directories, use no-follow file opens where supported, and enforce owner-only file modes.
- Bounded individual audit records to 8 KiB and made verification read records with a bounded line read.
- Added regression tests for terminal escaping, subprocess stream handling, unsafe directory permissions, audit symlinks and oversized records.
- Documented that Python in-process module registration and authorized_by conventions do not isolate malicious modules.


## 1.16.0 — EFES P10 Persistence and Lifecycle Management
- Added optional encrypted persistence for an explicit allowlist of EFES state families: legacy affect, core affect, mood, emotion graph and credential-free proposal inbox snapshots.
- Reused `EncryptedMemoryStore` AES-256-GCM/Argon2id storage with a versioned, authenticated envelope, transactional writes, integrity and compatibility checks, bounded retention, explicit deletion and lazy expiry.
- Added credential-free inbox entry/snapshot serialization and atomic snapshot replacement; reviewer bearer credentials remain RAM-only and must be re-issued after restart.
- Integrated optional proposal inbox recovery and write-through into the Host lifecycle; persistence failure rolls back the in-memory mutation.
- Added an explicit, non-destructive migration of the existing `efes-affect-v1` snapshot into the new envelope; the legacy adapter and format remain unchanged.
- Persistence is disabled by default. No action execution, ACP adapter, automatic migration, background save, plaintext export or new cryptographic subsystem was added.
- Added 39 P10 synthetic persistence and lifecycle tests, including a two-connection concurrent-writer regression and compatibility with pre-release P10 record IDs.

## 1.15.0 — EFES P9 Synthetic Evaluation
- Added a repeatable synthetic evaluation matrix covering functional repeatability, UNKNOWN propagation, immutable graph snapshots, mood stability, parameter ablation, proposal TTL and review-only boundaries.
- Added scripts/evaluate_efes.py to run the scenario suite and atomically write a versioned JSON evaluation report.
- Documented that synthetic regression tests do not establish psychological validity, consciousness or clinical performance.
- No automatic calibration, human-subject profiling, emotion inference or autonomous action loop was added.

## 1.14.0 — EFES P8 Host Integration
- Integrated the P7 ProposalInbox as an optional Host module registered before startup and managed by the real module lifecycle.
- Added HEARuntime and Host APIs to submit, inspect, review and expire proposals.
- Added short-lived reviewer bearer credentials, exact-scope PermissionGate capabilities, revocation and shutdown cleanup.
- Moved submission/review/expiry timestamps to the Host-owned UTC clock so callers cannot backdate reviews.
- Added metadata-only event contracts; tokens and raw proposal payloads are not emitted.
- The inbox remains RAM-only; external identity providers, MFA, durable inbox history, ACP and action execution are not included.

## 1.13.0 — EFES P7 Proposal Review Inbox
- Added an ephemeral RAM-only ProposalInbox for arbitrated motivational proposals.
- Added explicit arbitration policy allowlist, bounded pending capacity and idempotent duplicate handling.
- Added caller-driven TTL expiration and review metadata states ACKNOWLEDGED, DISMISSED and DEFERRED.
- Added batch capacity validation before commit so over-capacity submissions do not partially modify the inbox.
- Added 24 synthetic tests for policy allowlisting, lineage, deduplication, expiry, capacity, review states and absence of execution methods.
- The inbox is not wired into Host/ModuleManager/HEARuntime; no reviewer authentication, durable audit, ACP adapter, permissions or action execution.
- P0–P6 and legacy efes-affect-v1 remain unchanged.

## 1.12.0 — EFES P6 Motivational Proposal Arbitration
- Added TendencyConflictRule and versioned ArbitrationPolicy for explicit mutually exclusive TendencyKind pairs.
- Added TendencyArbitrator with deterministic priority/urgency ordering and optional preferred-kind override.
- Added ArbitrationResult separating selected, suppressed and expired proposals.
- Added suppression reasons for preferred-kind, priority and capacity limits.
- Added policy lineage, timestamp checks, bounded conflict rules and selected proposal caps.
- Added 18 synthetic P6 arbitration tests; no Host/ACP/tool/command integration or execution.
- P0–P5 and legacy efes-affect-v1 remain unchanged.

## 1.11.0 — EFES P5 Motivational Tendencies
- Added declarative TendencyRule, AppraisalCondition and operator contracts (GTE, LTE, BETWEEN).
- Added MotivationalEngine to evaluate versioned rules over numeric AppraisalProfile dimensions bound to an ACTIVE EmotionEpisode.
- Added non-executable MotivationalTendency proposals with priority, urgency, source lineage, provenance and bounded TTL.
- Added deterministic proposal IDs and stable priority/urgency ordering; multiple proposals can coexist.
- Missing, UNKNOWN, non-numeric and out-of-scale dimensions block a proposal with sanitized diagnostics.
- INFERRED appraisal evidence propagates to output tendency status.
- No default rules, action execution, command/tool fields, ACP calls, memory persistence, rule learning or conflict arbitration.
- Added 36 synthetic P5 tests; P0–P4 and legacy efes-affect-v1 remain unchanged.

## 1.10.0 — EFES P4 Core Affect & Mood Dynamics
- Added two-axis CoreAffectState contracts for valence [-1,1] and arousal [0,1]; legacy dominance is not included or migrated.
- Added a versioned configurable CoreAffectProjector with explicit weighted appraisal mappings and source-scale normalization.
- Added UNKNOWN propagation, traceable provenance and INFERRED status preservation; no default coefficients or confidence calibration are invented.
- Added serializable projection configuration and strict validation of axes, weights, ranges and timestamps.
- Added MoodDynamicsConfig, MoodState and MoodDynamics with explicit baselines, separate per-axis time constants, first-order exponential updates and explicit baseline decay.
- Mood updates are caller-driven, reject stale/future inputs, enforce configuration lineage and maintain bounded source history; no timers or background jobs.
- Added 70 synthetic P4 tests for affect axes, projection and mood dynamics.
- Legacy AffectVector, dominance axis and efes-affect-v1 remain unchanged; P4 is not connected to runtime, memory, LLM or ACP.

## 1.9.0 — EFES P3 Emotion Graph
- Added immutable EmotionGraph snapshots with concurrent active episodes and revisioned updates.
- Added typed GraphEndpoint and EmotionGraphEdge for episode/component relationships.
- Added seven relation types with explicit symmetric/directed semantics and duplicate checks.
- Validated edge endpoints, component IDs, source/target component semantics, provenance and timestamps.
- Added bounds of 128 episodes, 64 active episodes and 512 graph edges.
- Added 28 synthetic graph tests; no automatic relation inference, graph persistence or runtime integration.
- P0, P1, P2 and legacy efes-affect-v1 remain unchanged.

## 1.8.0 — EFES P2 Emotion Episode Core
- Added immutable EmotionEpisode snapshots created from AppraisalRunResult.
- Added typed EpisodeComponent records for appraisal and future component families.
- Preserved UNKNOWN dimensions as explicit episode components.
- Added versioned JSON serialization for components, episodes and lifecycle transitions.
- Added legal ACTIVE -> RESOLVED and ACTIVE -> SUPERSEDED transitions with immutable history.
- Added monotonic timestamps, unique component IDs, safe provenance and bounded component/history counts.
- Added 33 synthetic episode tests; no runtime persistence, episode concurrency manager or graph edges.
- P0, P1 and legacy efes-affect-v1 remain unchanged.

## 1.7.0 — EFES P1 Appraisal Engine
- Added AppraisalEngine with immutable, versioned schema and registered per-dimension evaluator interfaces.
- Added ten default dimensions covering goal relevance, novelty, goal congruence, expected consequences, agency attribution, controllability, coping potential, certainty, normative significance and experimental prediction error.
- Added numeric, categorical and structured-value definitions with strict input validation.
- Added a structured payload evaluator that reads only named fields from appraisal.observation events; it never parses free-form text.
- Added UNKNOWN fallback and sanitized diagnostics for missing evaluators, unsupported event types, missing fields and invalid/failing outputs.
- Added explicit schema ID/version lineage to AppraisalRunResult.
- Added 35 synthetic P1 tests. P0 contracts and the legacy efes-affect-v1 engine remain unchanged.
- P1 is not yet integrated with Host/runtime, LLM, memory, GS, avatar or ACP.

## 1.6.0 — EFES P0 Contracts
- Added standard-library-only EFES contracts: AffectiveEvent, EventProvenance, AppraisalDimension, NumericScale and AppraisalProfile.
- Added EvidenceStatus with explicit UNKNOWN handling; unknown is distinct from numeric zero or neutral.
- Added immutable, bounded JSON payload/context validation, safe identifiers, UTC-normalized aware timestamps and strict serialization contracts.
- Added ModulatorSpec and Modulator protocol with declared input keys and target dimensions.
- Added apply_modulator() validation for scope, profile lineage, monotonic timestamps and mandatory modulator provenance on changed dimensions.
- Exported the new contracts from hea.efes and hea.efes.core.
- Made legacy EFES engine symbols lazy-loaded so contract-only imports do not load encrypted-memory dependencies.
- Added 39 synthetic unit tests for contracts, serialization, immutability, uncertainty, modular scope and public API imports; all 367 project tests pass.
- Modernized PEP 639 license metadata and raised the build-time setuptools minimum to 77 to avoid the deprecation warning emitted by current setuptools.
- No new runtime dependency. The legacy AffectEngine and efes-affect-v1 behavior remain unchanged.
- P0 contracts are not yet connected to the HEA runtime or a live appraisal engine.

## 1.5.0 — Vision Input Core
- Added optional Pillow-based local image loading for PNG, JPEG and WEBP, with symlink rejection and byte/pixel/dimension limits.
- Added in-memory JPEG normalization with EXIF/source metadata removal.
- Added loopback-only llama.cpp multimodal adapter using image data URIs, without tools, proxies or redirects.
- Added `VisionService` and `HEARuntime.analyze_image_file()` with untrusted result marking and metadata-only runtime events.
- Added `vision-image` optional dependency; Pillow is not a core dependency and is not vendored.
- No remote image fetch, network endpoint, webcam capture, image persistence, automatic memory write or external action is enabled.
- Added image loader, transport, endpoint policy and runtime integration tests.


## 1.4.0 — GS & Avatar Core
- Added renderer-neutral EFES-to-expression mapping with bounded blend-shape channels and head-pose metadata.
- Added exponential smoothing with configurable time constant and per-second rate limit.
- Added explicit viseme cue timelines and numeric mouth-shape mapping.
- Added versioned JSON avatar frames and atomic local-file backend with size limits, fsync and private file mode.
- Added runtime avatar service, opt-in module registration and metadata-only events.
- Added asset catalog requiring a specific manually reviewed license and optional SHA-256 verification.
- Added a Godot 4.x GDScript reader example for MeshInstance3D blend shapes.
- No new Python dependency; Godot remains an optional external renderer and was not executed in this build environment.
- Added avatar mapping, smoothing, viseme, asset, JSON bridge and runtime integration tests.

## 1.3.0 — File-based Speech Pipeline
- Added a serialized VAD → WAV segment crop → STT → text chat → TTS pipeline for caller-supplied audio files.
- Added input WAV metadata verification against VAD results, bounded input size/duration/segment count and temporary segment cleanup.
- Added validated, unique WAV output paths and cleanup for failed or invalid TTS artifacts.
- Added OUTPUT_READY and PLAYBACK_STARTED turn transitions to distinguish generated audio from actual external playback.
- Added metadata-only speech pipeline completion events; no transcript, reply text or local path is emitted.
- Kept microphone capture, background recording, audio streaming and playback out of scope.
- Added 11 dedicated pipeline integration tests.

## 1.2.0 — Voice Activity & Turn Control
- Added optional Silero VAD adapter for explicit local WAV input, mono 16-bit PCM at 8 or 16 kHz.
- Added audio byte/duration/segment limits and validated, non-overlapping sample intervals.
- Added a deterministic turn-state machine with IDLE, LISTENING, PROCESSING, SPEAKING and INTERRUPTED states.
- Added bounded transition history and explicit barge-in signaling for host-owned audio players.
- Integrated optional VAD and turn control into HEARuntime with metadata-only events.
- VAD tests use synthetic WAVs and a stub Silero module; no live microphone, real model or audio playback is tested.

## 1.1.0 — Local Speech I/O
- Added file-based whisper.cpp STT and OHF-Voice Piper TTS adapters using argument arrays and `shell=False`.
- Added bounded audio/text sizes, process timeouts, explicit local model paths and validated WAV output.
- Added runtime STT/TTS dependency injection and metadata-only transcription/synthesis events.
- Added synthetic executable tests for argument handling, missing files, malformed output, limits and overwrite refusal.
- No microphone capture, VAD, streaming, wake-word, diarization, playback, external network or model downloads are enabled.
- No speech engine or model/voice asset is bundled; review upstream engine and per-model licenses.

## 1.0.0 — Integrated Runtime
- Added `HEARuntime` facade coordinating host lifecycle, module readiness, local LLM/chat, encrypted memory, EFES, ACP and technical identity.
- Added metadata-only runtime events for chat, EFES, ACP and identity; event delivery is best-effort after committed operations.
- Added explicit opt-in for chat memory retrieval and EFES numerical-state persistence; no transcript auto-save.
- Added runtime feature flags, health surface and local text-only `hea-runtime` CLI.
- Added integration matrix, runtime guide and 223-test verification report.
- Module entries are same-process readiness markers, not OS isolation; ACP remains caller-driven and no external action tools are enabled.
- No real model/hardware integration or installation on target Arch laptop is claimed.

## 0.9.0 — Evidence-based Identity
- Added a technical self-profile with claim types for capabilities, limitations, configuration and observed operational patterns.
- Added immutable evidence references to exact encrypted memory record versions.
- Added minimum support-count, observation-span, confidence and contradiction checks.
- Added versioned submit, revise, merge, retire and reload operations.
- Added encrypted autobiographical storage for profile claims; raw evidence text is not copied into the identity profile.
- Added 28 identity-specific tests for acceptance, rejection, conflicts, recovery and persistence failures.
- Identity is a technical data model only; no personality, user-attachment or subjective-experience claims are generated.


## 0.8.0 — ACP Core (bounded autonomous processing)
- Added structured candidates with safe identifiers and bounded JSON payloads.
- Added sealed allowlist of explicitly registered internal operations.
- Added deterministic scoring, risk filtering, exact deduplication and topic cooldown.
- Added per-cycle and in-memory UTC daily step/token/time budgets.
- Added operation timeout, failure isolation, reserved-budget accounting and IDLE behavior.
- Added bounded topic/duplicate history and 32 ACP-specific tests.


## 0.7.0 — EFES Core (functional affect-state emulation)
- Added deterministic appraisal mapping from bounded, named numeric signals.
- Added bounded valence/arousal/dominance vectors and stable time-constant dynamics.
- Added baseline decay, versioned snapshots and safe event/source identifiers.
- Added optional encrypted persistence using one versioned internal memory record; no raw event text is stored.
- Added 25 EFES-specific tests with synthetic signal inputs.


## 0.6.0 — Text Chat & Explicit Memory Retrieval
- Added RAM-only text chat sessions with bounded user/assistant history.
- Added local LLM integration through the existing tool-free LLM service.
- Added explicit opt-in lexical memory retrieval; SECRET records are excluded.
- Marked retrieved memory as untrusted, JSON-encoded context.
- Added `hea-chat` CLI with `/clear` and `/exit`; no transcript persistence or automatic memory writes.
- Added 21 chat tests using a deterministic capture backend and synthetic encrypted records.

## 0.5.0 — Encrypted Memory Core
- Added AES-256-GCM encrypted SQLite memory persistence.
- Added Argon2id key derivation with bounded, stored KDF parameters.
- Added random 96-bit nonce reservation registry and authenticated record metadata.
- Added episodic, semantic, procedural and autobiographical record types.
- Added append, read, versioned update, history, filtered listing and forget operations.
- Added encrypted SQLite backup and interactive `hea-memory` commands.
- Added file permission restrictions, WAL, FULL synchronous mode and recovery-safe transactions.
- Added 25 dedicated memory tests for passphrase handling, ciphertext tampering, version history, backups, deletion and plaintext leakage.
- Deletion removes active versions but does not guarantee removal from old backups, snapshots or storage wear-leveling copies.

## 0.4.0 — LLM Integration
- Added replaceable LLM backend protocol and local-only llama.cpp adapter.
- Added request/result validation, mock backend, JSON output contracts and benchmark command.

## 0.3.0 — Module Runtime
- Added explicit module manifests, dependency resolution and lifecycle management.

## 0.2.0 — Security & Contracts
- Added strict versioned event contracts, default-deny capabilities and hash-chained audit log.

## 0.1.0 — Core Foundation
- Added deterministic host lifecycle, bounded event bus, TOML configuration and structured logging.
