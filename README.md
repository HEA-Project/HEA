# HEA — Human Emulation Architecture

**Version:** 1.32.0

**Software release:** v1.32.0 — Explicit LM → VisionService → EFES Perception Bridge
**Specification baseline:** HTS v1.0
**Runtime requirements:** Python 3.11+; cryptography and argon2-cffi for encrypted memory

**KPSP:** The `hea` and `hea-runtime` CLI launchers use an application-level worker supervisor on POSIX systems. It detects a stalled event loop or unexpected worker exit, records a redacted incident and presents a local emergency screen or terminal fallback. It does not prevent operating-system or hardware crashes. See [docs/KPSP.md](docs/KPSP.md) for scope, configuration and limitations.


HEA is a modular functional-emulation project coordinated by a deterministic host. Its internal variables are computational representations and do not demonstrate consciousness or subjective feelings.

## Included in v1.32.0

Everything from v0.1.0–v1.31.0, plus:
- Added caller-driven WorkspacePerceptionBridge connecting one assigned LM capture to the existing local VisionService and EFES.
- Added strict hea.workspace-observation.v1 JSON parsing with six allowlisted non-personal UI indicator kinds, normalized regions, duplicate-key rejection and bounded output.
- Added typed INFERRED perceptual observations and one provenance-bound AffectiveEvent per accepted signal.
- Added explicit WorkspaceSignalRule mappings for event types and caller-owned appraisal values; absent dimensions remain UNKNOWN.
- Added optional EmotionProfileEngine matching and EpisodeManager commits using an explicit profile catalogue.
- Preserved capture duration and applied privacy-mask IDs through observation and event metadata.
- Public bridge results exclude image bytes, prompt and free-form VLM response text.
- Default vision backend is loopback-only; custom backends require explicit opt-in. No automatic capture, OCR, face/voice analysis, personal emotion inference, persistence, Host action or remote vision endpoint was added.

See docs/WORKSPACE-EFES-BRIDGE.md, docs/INTEGRATION-MATRIX-v1.32.md and docs/VERIFICATION-v1.32.md.

## Included in v1.31.0

Everything from v0.1.0–v1.30.0, plus:
- Added opt-in I11 episode enrichment from exact, versioned EmotionProfile definitions.
- Added I12 optional extended appraisal schema (16 dimensions), with six source-declared appraisal fields; the ten-dimension default schema remains unchanged.
- Materialized declarative profile component templates as bounded CONTEXT components; templates remain data and are never executed.
- Attached CoreAffectState as separate valence and arousal components while preserving UNKNOWN independently on each axis.
- Attached explicitly supplied MoodState as background dimensional context, labelled as a technical state rather than subjective feeling.
- Attached bounded MotivationalTendency proposals to their deterministic episode identity; they remain non-executable metadata.
- Included profile and supplied context snapshots in the idempotency fingerprint so context changes cannot silently reuse an earlier enriched episode.
- Preserved the original two-argument EpisodeManager API and all existing episode lifecycle rules.
- Fixed the package-level __version__ declaration to match the released package version.

See docs/EFES-EPISODE-ENRICHMENT.md, docs/EFES-APPRAISAL-EXTENDED.md, docs/EFES-EPISODE-MANAGER.md, docs/INTEGRATION-MATRIX-v1.31.md and docs/VERIFICATION-v1.31.md.

## Included in v1.23.0

Everything from v0.1.0–v1.22.0, plus:
- Added versioned SentimentDisposition, structured SentimentEvidence, explicit SentimentEvaluationPolicy and strict serialization contracts.
- Added an explicit NonPersonalTargetRegistry for concepts, projects, tasks, software components, artifacts and technical resources. Personal/account/relationship target namespaces are rejected.
- Added deterministic SentimentEngine evaluation for POSITIVE, NEGATIVE, AMBIVALENT and UNRESOLVED outcomes, with declared evidence windows, contradiction handling and opt-in valence/importance metrics.
- UNKNOWN/insufficient evidence remains UNRESOLVED; INFERRED evidence remains marked INFERRED; confidence is not fabricated or calibrated.
- Added immutable revision history, optimistic concurrency checks, idempotent retries, explicit retraction/expiry, bounded export and deletion.
- Added optional P10 encrypted persistence using a distinct SENTIMENT_DISPOSITIONS allowlist entry. Persistence remains disabled unless explicitly configured; no second crypto implementation was introduced.
- Added 72 I4 sentiment tests and 9 P10 integration tests for encrypted storage, restore, rollback, explicit deletion and allowlist enforcement.
- I4 does not ingest conversations or raw text, profile people, infer attachment, create psychological claims, connect Host/LLM, or execute actions.
- I1–I3 and the P5 ConditionOperator public API remain compatible; no new runtime dependency was added.

See docs/EFES-SENTIMENT-DISPOSITION.md, docs/EFES-PROFILES.md, docs/EFES-PROFILE-ENGINE.md, docs/EFES-EPISODE-MANAGER.md, docs/INTEGRATION-MATRIX-v1.23.md and docs/VERIFICATION-v1.23.md. Earlier I1–I3 verification reports remain in docs/VERIFICATION-v1.20.md through docs/VERIFICATION-v1.22.md.

## Included in v1.30.0

Everything from v0.1.0–v1.29.0, plus:
- Added normalized per-area privacy masks to LM. Masks are applied before JPEG encoding, and their identifiers are recorded in frame metadata.
- Added capture SHA-256 digest and elapsed capture duration to WorkspaceFrame metadata.
- Added explicit coordinate mapping from desktop cursor positions to frame pixels and normalized coordinates.
- Added opt-in, bounded, in-memory cursor sampling history and path/speed summaries. History is disabled by default and cleared on LRMM shutdown.
- Added reason-coded EFES modulator abstentions, one-based stage indices, explicit outcomes and a stable SHA-256 fingerprint for the ordered modulator configuration.
- Added continuity validation across the profile chain reported by ModulationPipelineResult.
- Extended sentiment traces with reason-coded evidence exclusions, including simultaneous reasons when an item is both stale and disallowed by policy.
- Kept all new behavior explicit and opt-in; no background capture, cursor polling, memory persistence, automatic emotional modulation or action execution was added.

See docs/LM.md, docs/LRMM.md, docs/EFES-MODULATORS.md, docs/EFES-SENTIMENT-TRACE.md, docs/INTEGRATION-MATRIX-v1.30.md and docs/VERIFICATION-v1.30.md.

## Included in v1.29.0

Everything from v0.1.0–v1.28.0, plus:
- Added explicit NumericContextModulator and bounded ModulatorPipeline for structured appraisal context. UNKNOWN abstains, INFERRED propagates, provenance is extended and out-of-scale adjustments are rejected.
- Added SentimentEngine.evaluate_with_trace() with metadata-only evidence contributions; the original proposal algorithm and SentimentDisposition schema remain unchanged.
- Added Lorkspace Module (LM) for caller-driven, bounded screenshot capture from explicitly assigned work areas.
- Added Lursor MiniModule (LRMM) for assigned-area cursor observation and separately opt-in pointer movement. It never clicks or types.
- Added Linux Wayland (grim/Hyprland) and Windows (MSS/Win32) adapters, optional desktop dependencies and synthetic backend tests.
- Added in-memory `VisionService.analyze_bytes()` so an LM frame can be passed through the existing safe image normalization path to a local VLM without a temporary file.
- LM and LRMM remain independent optional modules; neither is automatically enabled by HEARuntime.

See docs/EFES-MODULATORS.md, docs/EFES-SENTIMENT-TRACE.md, docs/LM.md, docs/LRMM.md, docs/INTEGRATION-MATRIX-v1.29.md and docs/VERIFICATION-v1.29.md.

## Included in v1.27.0

Everything from v0.1.0–v1.26.0, plus:
- Optional `efes.integration` Host lifecycle module and HEARuntime facade for I5 AffectiveRepresentation, I6 RegulationRunResult and I7 OperationalNeedRunResult.
- Three metadata-only INTERNAL events for representation updates, regulation proposal summaries and operational-need summaries.
- Three new P10 encrypted state kinds with explicit per-kind allowlisting and startup restoration.
- Persistence is committed before in-memory acceptance/event publication; failures fail closed. Event delivery failure is reported but does not roll back committed state.
- Duplicate submissions are idempotent; restored state is not automatically republished.
- No proposal application, ACP conversion, task execution, resource reservation, telemetry collection or background worker.

See docs/EFES-I8-HOST-INTEGRATION.md, docs/INTEGRATION-MATRIX-v1.27.md and docs/VERIFICATION-v1.27.md.

## Included in v1.26.0

- Added explicit operational metric provider descriptors/registry and typed metric snapshots.
- Added eight operational metric families, fixed units/ranges, freshness/evidence checks and versioned OperationalNeed scheduling signals.
- UNKNOWN is represented without fabricated values; INFERRED remains distinct and requires explicit policy permission.
- I7 does not collect system telemetry, reserve resources, schedule processes or execute tasks.

See docs/EFES-OPERATIONAL-NEEDS.md, docs/INTEGRATION-MATRIX-v1.26.md and docs/VERIFICATION-v1.26.md.

## Included in v1.25.0

- Added deterministic RegulationEngine with BOUND, DECAY_TO_BASELINE, ABSTAIN, REQUEST_REASSESSMENT and HOLD.
- Proposals are immutable, versioned, target/revision-bound and expiring; reassessment requires fresh evidence and finite budget.
- The engine emits proposals only and never applies changes or executes actions.

See docs/EFES-REGULATION.md, docs/INTEGRATION-MATRIX-v1.25.md and docs/VERIFICATION-v1.25.md.

## Included in v1.24.0

- Added deterministic, read-only AffectiveRepresentation over eight typed source families.
- Unknown, inferred, unavailable and stale inputs remain distinguishable; snapshots are immutable and content-bound.
- No source mutation, free-text ingestion or persistence is introduced by I5.

See docs/EFES-AFFECTIVE-REPRESENTATION.md, docs/INTEGRATION-MATRIX-v1.24.md and docs/VERIFICATION-v1.24.md.

## Included in v1.17.0

Everything from v0.1.0–v1.16.0, plus:
- Thread-safe ProposalInbox operations: concurrent duplicate submissions, capacity checks, review transitions, snapshots and restore operations are serialized with a re-entrant lock.
- Host adapter operation serialization across startup, shutdown, submission, review, expiry and durable checkpoint/rollback.
- Synchronized reviewer grant/revoke registry with an enforced 64-credential capacity under concurrent callers.
- Thread-safe legacy AffectEngine updates/decay and legacy encrypted persistence adapter.
- Atomic version-history updates through P10's encrypted memory upsert from independent SQLite connections.
- Deterministic local stress runner: scripts/stress_efes.py, with bounded workers/rounds/capacity and atomic JSON reports.
- P11 does not merge independent in-memory inboxes from multiple Host instances, add distributed locking, isolate untrusted code or introduce action execution.

See docs/EFES-CONCURRENCY.md, docs/INTEGRATION-MATRIX-v1.17.md and docs/VERIFICATION-v1.17.md.

## Included in v1.16.0

Everything from v0.1.0–v1.15.0, plus:
- Optional encrypted persistence for a small, explicit allowlist of EFES state families: legacy affect, core affect, mood, emotion graph and credential-free proposal inbox snapshots.
- Reuse of the existing AES-256-GCM/Argon2id memory store with versioned envelopes, atomic SQLite upserts, integrity and compatibility checks, bounded retention, explicit deletion and lazy expiry.
- Stable record identifiers are HMAC-derived from the unlocked memory key; concurrent first saves through independent adapters/connections converge on one versioned record.
- Pre-release P10 snapshots retain their existing record IDs when updated, avoiding a data rewrite or loss during the transition.
- Storage of the proposal inbox without bearer credentials; reviewer credentials remain RAM-only and are re-issued after restart.
- Host start-up recovery and write-through for the proposal inbox, with rollback of the in-memory mutation when a persistence write fails.
- Automatic legacy affect migration is not performed; an explicit, non-destructive migration method copies the existing `efes-affect-v1` snapshot into the P10 envelope.
- Persistence remains disabled by default and does not add action execution, ACP integration, automatic calibration or empirical psychological claims.
- Security hardening in this release includes terminal-control sanitization, bounded speech subprocess output and safer encrypted-memory/audit file handling; see docs/SECURITY.md.
- P10 storage contract and verification: docs/EFES-PERSISTENCE.md, docs/INTEGRATION-MATRIX-v1.16.md and docs/VERIFICATION-v1.16.md.

## Included in v1.15.0

Everything from v0.1.0–v1.14.0, plus:
- Reproducible P9 synthetic evaluation matrix for repeatability, UNKNOWN propagation, immutable graph snapshots, mood stability, parameter ablation, proposal TTL and review-only semantics.
- scripts/evaluate_efes.py runner with atomically written, versioned JSON result reports.
- Explicit separation between software regression evidence and empirical psychological validation; no claims of human emotion or subjective experience.

## Included in v1.14.0

Everything from v0.1.0–v1.13.0, plus:
- Optional Host-managed efes.proposal_inbox module registered before Host startup and managed through the real module lifecycle.
- HEARuntime APIs to submit proposals, list entries, review statuses and refresh expiration.
- Short-lived reviewer bearer credentials, exact-scope PermissionGate capabilities, revocation and shutdown cleanup.
- Host-owned UTC timestamps; callers cannot backdate proposal submission or review.
- Metadata-only event contracts for submission, review and expiry.
- No external identity provider, MFA, durable inbox storage, ACP adapter or action execution.

## Included in v1.13.0

Everything from v0.1.0–v1.12.0, plus:
- Ephemeral RAM-only ProposalInbox for review of selected motivational tendencies.
- Explicit allowlist of accepted arbitration policy IDs.
- Bounded pending capacity, idempotent duplicate handling and caller-driven expiry.
- Review metadata states: ACKNOWLEDGED, DISMISSED and DEFERRED; these record inspection only and do not approve actions.
- At that release, no Host/ModuleManager/HEARuntime integration, reviewer authentication adapter or action execution.

## Included in v1.12.0

Everything from v0.1.0–v1.11.0, plus:
- Versioned ArbitrationPolicy with explicit mutually-exclusive TendencyKind pairs.
- TendencyArbitrator separates selected, suppressed and expired motivational proposals.
- Preferred-kind rules may override relative priority for an explicit conflict pair.
- Without an explicit preference, priority, urgency and stable ID order provide deterministic tie-breaking.
- Bounded selected proposal count and expiry validation.
- No Host/ACP adapter, planner, memory persistence, command or tool execution.

## Included in v1.11.0

Everything from v0.1.0–v1.10.0, plus:
- Declarative, versioned motivational rules with numeric appraisal predicates (GTE, LTE and BETWEEN).
- Non-executable MotivationalTendency proposals linked to active episodes, appraisal profiles and source dimensions.
- Explicit priority, urgency and TTL with deterministic proposal IDs and expiry checks.
- UNKNOWN and non-numeric dimensions do not match; INFERRED evidence status propagates to proposals.
- Multiple proposals may coexist and are sorted; no conflict arbitration, planning or action execution.
- No tool/command fields, ACP integration, memory persistence or background jobs.

## Included in v1.10.0

Everything from v0.1.0–v1.9.0, plus:
- Two-axis CoreAffectState for valence and arousal, keeping legacy dominance separate.
- Explicit versioned CoreAffectProjector with caller-supplied weighted appraisal mappings.
- Numeric dimension normalization using each AppraisalDimension's declared scale.
- UNKNOWN propagation when configured inputs are missing/unknown/non-numeric.
- INFERRED epistemic status preserved through projection; no uncalibrated confidence is fabricated.
- Caller-driven MoodDynamics with explicit baseline, independent axis time constants, immutable revisions and configurable elapsed-time bounds.
- Explicit decay toward baseline; no background thread, timer or autonomous mood process.

## Included in v1.9.0

Everything from v0.1.0–v1.8.0, plus:
- Immutable EmotionGraph snapshots that hold multiple concurrent episodes.
- Typed episode-level and component-level endpoints and relations.
- Symmetric/directed relation semantics, duplicate checks and source/component validation.
- Structural relations for co-occurrence, shared context, overlap, conflict, superseding and generic association.
- Bounded graph size (128 episodes, 64 active, 512 edges) and revisioned immutable updates.
- No automatic relation inference, causal model, persistence or runtime integration.

## Included in v1.8.0

Everything from v0.1.0–v1.7.0, plus:
- Immutable functional EmotionEpisode snapshots created from appraisal results.
- Typed EpisodeComponent records with source profile references, status, confidence and provenance.
- Versioned episode serialization and strict input validation.
- Lifecycle transitions ACTIVE -> RESOLVED and ACTIVE -> SUPERSEDED, with immutable history and monotonic timestamps.
- Bounded component values, component counts and lifecycle history.
- No episode manager, concurrency policy, graph edges, memory persistence or runtime integration.

## Included in v1.7.0

Everything from v0.1.0–v1.6.0, plus:
- Standalone EFES appraisal orchestration over structured AffectiveEvent objects.
- Versioned appraisal schemas with ten initial numeric, categorical and structured dimensions.
- Registered dimension evaluator protocol and bounded structured-payload adapter.
- Safe diagnostics for missing, unsupported, invalid or failing observations; unknown values remain UNKNOWN rather than becoming neutral zeros.
- Explicit schema lineage in AppraisalRunResult.
- No free-form text parsing, automatic LLM inference, psychological labels or runtime integration.
- Legacy AffectEngine and efes-affect-v1 remain unchanged.

## Included in v1.5.0

Everything from v0.1.0–v1.4.0, plus:

- SQLite memory records encrypted with AES-256-GCM using PyCA cryptography.
- Passphrase-based key derivation using Argon2id via argon2-cffi.
- Random 96-bit nonces reserved uniquely within the database.
- AAD binds each ciphertext to database ID, record ID and version.
- Episodic, semantic, procedural and autobiographical record classes.
- Immutable record history with versioned updates.
- Filtering by record type and substring; vector retrieval is not yet included.
- Forget, encrypted backup and interactive management commands.
- RAM-only text chat with bounded history and optional explicit lexical retrieval; no automatic transcript writes.
- EFES appraisal and bounded valence/arousal/dominance state dynamics.
- Optional persistence of numerical EFES state through encrypted memory; no raw event text.
- ACP candidate scheduler with explicit internal-operation registry, deduplication, cooldown and per-cycle/daily budgets.
- Evidence-based technical identity profile with capabilities, limitations, configuration and operational-pattern claims.
- Claim acceptance gated by distinct encrypted memory references, observation span, confidence and contradiction checks.
- Versioned submit, revise, merge, retire and reload; profile contains evidence references, not copied source text.
- Integrated `HEARuntime` facade with deterministic startup/shutdown, feature availability and metadata-only runtime events.
- Opt-in local LLM chat, encrypted-memory retrieval, EFES persistence, ACP scheduler and evidence-backed identity under one asynchronous runtime API.
- `hea-runtime` CLI for local text-only sessions; no automatic transcript persistence or external action tools.
- Optional, file-based whisper.cpp STT and Piper TTS adapters, with argument-array process invocation and bounded inputs/outputs.
- Optional Silero VAD adapter for caller-supplied mono 16-bit PCM WAV files at 8 or 16 kHz; model loading is lazy.
- Deterministic turn-state controller with legal transition checks, bounded 256-entry history, explicit interruption signaling and OUTPUT_READY state.
- Runtime metadata-only events for VAD results and turn changes; no transcript, local path or audio content is placed in these events.
- File-based VAD → segment cropping → STT → text chat → TTS pipeline; generated WAV files are left in the caller-selected output directory.
- Renderer-agnostic GS expression mapper from EFES `[valence, arousal, dominance]` to bounded blend-shape and pose channels.
- Exponential expression smoothing with a configurable per-second slew limit.
- Explicit viseme timeline and mapping for externally supplied phoneme/viseme timing; no automatic forced alignment is claimed.
- Optional atomic JSON-file avatar bridge with private file permissions and metadata-only runtime events.
- Godot 4.x reader example that polls the JSON snapshot and applies existing MeshInstance3D blend shapes.
- Avatar asset catalog requiring a specific, manually reviewed license declaration and optional SHA-256 verification.
- OUTPUT_READY distinguishes generated audio from playback actually started by an external application.
- No microphone capture, background recording, live audio stream or automatic playback.
- Optional Pillow-based image loader for caller-supplied local PNG, JPEG and WEBP files; strips source metadata by re-encoding to JPEG and enforces byte, pixel and dimension limits.
- Local-only llama.cpp multimodal adapter using the `/v1/chat/completions` image data-URI format; endpoint must be loopback and redirects/proxies are disabled.
- Explicit `HEARuntime.analyze_image_file()` integration with metadata-only events; image bytes and model response are not written to memory or logs.
- Vision outputs are always marked untrusted; no tools, external actions, remote URL fetching, camera capture or automatic memory writes are enabled.

## EFES P0 contracts (v1.6.0)

v1.6.0 adds the first typed contracts for the next EFES architecture:
- `AffectiveEvent` and `EventProvenance` for bounded, structured event input.
- `AppraisalDimension` and `AppraisalProfile` for explicit value, uncertainty, scale and provenance.
- `EvidenceStatus.UNKNOWN` to distinguish unavailable information from zero or neutral.
- `ModulatorSpec` and the `Modulator` protocol for reviewed factors with declared inputs and target dimensions.
- `apply_modulator()` to validate scope, output lineage and modulator provenance.

The contracts use only the Python standard library and are not yet connected to the runtime, LLM, memory or avatar. The previous `AffectEngine` and `efes-affect-v1` algorithm remain available and unchanged. See `docs/EFES-CONTRACTS.md` and `spec/EFES/MODEL-FOUNDATION-v0.1.md`.

## Security model

The SQLite database stores encrypted record payloads; record IDs, version numbers, nonces and KDF metadata remain visible. The passphrase is never stored. The KDF parameters are bounded before use to resist malicious metadata values. The key is held in memory only while the database is unlocked; Python cannot guarantee complete erasure of every temporary key copy.

AES-GCM authenticates ciphertext and associated data. Nonces are 96-bit random values and are registered in the database to reject duplicates. See the library documentation and its nonce-reuse warning before changing this design:

- https://cryptography.io/en/stable/hazmat/primitives/aead/
- https://argon2-cffi.readthedocs.io/en/stable/api.html

## Important deletion limitation

`forget(record_id)` removes all active versions, checkpoints the WAL and vacuums the active database. It does **not** guarantee removal from previously created backups, filesystem snapshots, SSD remapped blocks or other copies. Delete or expire backups separately under a documented retention policy.

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
hea --version
hea-memory init --db ~/.local/share/hea/memory.sqlite3
hea-memory verify --db ~/.local/share/hea/memory.sqlite3
```

The passphrase is requested interactively and is not accepted as a command-line argument. Do not put it in shell history, environment variables or logs. Keep a recovery method under the user's own control; loss of the passphrase makes encrypted records unrecoverable.

## API example with synthetic data

```python
from getpass import getpass
from hea.memory import EncryptedMemoryStore, MemoryKind

passphrase = getpass("Memory passphrase: ")
with EncryptedMemoryStore.open("memory.sqlite3", passphrase=passphrase) as memory:
    record = memory.add(
        MemoryKind.SEMANTIC,
        "Synthetic test fact",
        source="unit-test",
        confidence=1.0,
        importance=0.2,
        sensitivity="INTERNAL",
        tags=("test",),
    )
    print(record.record_id)
```

Do not put real passphrases into source code. This snippet only shows the API shape; use an interactive passphrase provider in applications.

## Commands

```bash
hea-memory init --db PATH
hea-memory verify --db PATH
hea-memory list --db PATH
hea-memory backup --db PATH --output BACKUP_PATH
hea-chat --config config/hea.toml
hea-runtime --config config/hea.toml
```

## Verification

```bash
PYTHONPATH=src python3 -m compileall -q src tests
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m hea --check --config config/hea.toml
```

## Text chat (v0.6.0)

The local text chat engine uses the LLM service and can optionally retrieve a small set of memory records. Conversation history stays in RAM by default, is not automatically saved to memory, and can be cleared with `/clear`. Memory retrieval is disabled by default and requires an explicit `use_memory=True` call or the CLI's `--use-memory` flag. `SECRET` records are always excluded. Retrieved content is marked as untrusted data. See `docs/CHAT.md`.

```bash
hea-chat --config config/hea.toml
hea-chat --config config/hea.toml --memory-db ~/.local/share/hea/memory.sqlite3 --use-memory
```

## EFES core (v0.7.0)

EFES uses explicit numeric appraisal inputs to update a bounded vector (valence, arousal, dominance). The coefficients and time constants are prototype engineering defaults, not scientifically validated psychological parameters. EFES has no authority over tools, memory permissions or communication. Persistence is optional and allowlisted: the legacy adapter stores numerical snapshots, while P10 can also store selected core-affect, mood, graph and credential-free inbox snapshots in encrypted memory. See docs/EFES.md and docs/EFES-PERSISTENCE.md.

## ACP core (v0.8.0)

ACP accepts a finite list of structured candidates, ranks them, filters risk and duplicates, and executes only explicitly registered internal operations under bounded budgets. Empty or ineligible workloads remain idle. The daily budget ledger is RAM-only and resets after process restart; operation registration is not an OS sandbox. No external-action API or autonomous background daemon is included. See `docs/ACP.md`.

## Evidence-based identity (v0.9.0)

The identity engine stores a technical profile, not a personality or relationship model. Claim types are limited to capabilities, limitations, configuration and observed operational patterns. Every active claim references exact versions of encrypted episodic, semantic or procedural records. By default a claim needs at least two distinct support records observed on at least two UTC dates and a minimum evidence confidence; only one version of each record ID may be used; contradictory records reduce confidence. Claims are versioned, may be explicitly revised or retired, and are stored as encrypted autobiographical records with INTERNAL sensitivity. The engine does not generate its own claims and does not infer subjective feelings or user attachment. See `docs/IDENTITY.md`.

## Integrated runtime (v1.0.0)

`HEARuntime` coordinates the implemented subsystems through one asynchronous lifecycle. Optional LLM, memory and ACP components are not created implicitly. The module manager tracks service readiness and dependency order in the same process; this is not OS process isolation.

Run the local text runtime after starting llama.cpp on the configured loopback endpoint:

```bash
hea-runtime --config config/hea.toml
```

Optional encrypted memory retrieval must be requested explicitly:

```bash
hea-runtime --config config/hea.toml \
  --memory-db ~/.local/share/hea/memory.sqlite3 \
  --use-memory
```

The passphrase is requested interactively and is not accepted as a command-line argument. Providing a memory database without `--use-memory` does not include memories in prompts. Chat transcripts stay in RAM and are not automatically written to memory. `/clear` clears the current session.

EFES updates are explicit numerical operations; persistence requires `persist_efes=True` and an unlocked encrypted store. ACP runs only when an `ACPEngine` with a sealed, trusted internal-operation registry is injected and the caller explicitly supplies candidates. No autonomous background loop or external actions are enabled. Identity claims require caller-supplied evidence references and represent technical configuration/capability data, not a personality or relationship model.

See `docs/RUNTIME.md`, `docs/INTEGRATION-MATRIX-v1.0.md`, `docs/INTEGRATION-MATRIX-v1.1.md`, `docs/INTEGRATION-MATRIX-v1.2.md`, `docs/VERIFICATION-v1.0.md`, `docs/VERIFICATION-v1.1.md`, `docs/VERIFICATION-v1.2.md`, `docs/VERIFICATION-v1.3.md`, `docs/VERIFICATION-v1.4.md`, `docs/INTEGRATION-MATRIX-v1.3.md`, `docs/INTEGRATION-MATRIX-v1.4.md`, `docs/AVATAR.md`, `docs/GODOT-BRIDGE.md`, `docs/VISION.md`, `docs/INTEGRATION-MATRIX-v1.5.md`, `docs/VERIFICATION-v1.5.md`, `docs/SPEECH-PIPELINE.md`, `docs/SPEECH.md`, `docs/SPEECH-DEPENDENCIES.md`, `docs/VAD.md`, `docs/TURN-CONTROL.md` and `docs/INSTALL-ARCH.md`.

## Local speech I/O (v1.1.0)

HEA can optionally use an installed whisper.cpp CLI for STT and the OHF-Voice Piper Python CLI for TTS. These are injected explicitly into `HEARuntime`; HEA does not download or redistribute their binaries, Whisper weights or voice models. The exact voice model license must be checked in its `MODEL_CARD`. The Piper engine is GPL-3.0-or-later and its voice assets are licensed separately.

The v1.1 STT/TTS adapters are file-based: the caller supplies a local recording and a destination WAV path. That release did not include VAD. v1.2.0 adds optional file-based VAD and a separate turn-state controller; it still does not activate a microphone, record in the background, play audio, stream or wake on a word. Runtime speech events never contain transcript text, synthesized text or local file paths. See `docs/SPEECH.md`, `docs/SPEECH-DEPENDENCIES.md`, `docs/VAD.md`, `docs/TURN-CONTROL.md` and the versioned verification reports.

## Voice activity and turn control (v1.2.0)

`SileroVADBackend` optionally detects speech intervals in a caller-supplied mono, 16-bit PCM WAV file (8 kHz or 16 kHz). It is loaded lazily and uses the Silero ONNX CPU path by default. Install the optional dependency with `python -m pip install '.[vad-silero]'`; this extra may install PyTorch, ONNX Runtime and NumPy. The model is not downloaded at runtime by HEA.

`TurnController` implements IDLE, LISTENING, PROCESSING, SPEAKING and INTERRUPTED. A user barge-in while SPEAKING sets `output_cancel_required`; the host application must stop its own player. HEA itself has no audio player or microphone interface. Callers explicitly submit turn transitions; VAD results do not trigger state transitions implicitly. See `docs/VAD.md` and `docs/TURN-CONTROL.md`.

## Not yet implemented

Semantic embeddings/vector retrieval, background consolidation, key rotation, hardware-calibrated KDF settings, autonomous candidate generation, automatic identity proposal generation, live microphone capture, live speech streaming, wake-word detection, speaker diarization, audio playback, automatic VAD-to-turn orchestration, avatar rendering, vision, web research and OS-level process isolation. Chat does not automatically write to the encrypted memory store. EFES persistence is separate and opt-in.

## License

MIT. See `LICENSE`.


## File-based speech pipeline (v1.3.0)

When VAD, STT, TTS and an LLM-backed chat session are explicitly configured, `HEARuntime.process_voice_file(session, audio_path, output_directory, use_memory=False)` performs VAD, crops each detected mono 16-bit PCM WAV interval into a temporary file, transcribes it, sends the transcript through the existing RAM-only chat session, and synthesizes one WAV response per non-empty segment. The input is limited by size/duration/segment budgets; the output directory must already exist. The chat history remains in RAM unless the application explicitly exports it, and memory retrieval is still disabled by default.

The pipeline ends in `OUTPUT_READY`: audio files have been created but are not playing. The application must explicitly call `transition_turn(SPEAKING, PLAYBACK_STARTED)` when its own player starts, then `transition_turn(IDLE, PLAYBACK_FINISHED)` after playback. It may cancel output from `OUTPUT_READY`. HEA includes no audio player, microphone access, live capture, background recording, streaming or automatic playback. Runtime events contain only counts and timing metadata, never transcript text, reply text, or local file paths. See `docs/SPEECH-PIPELINE.md`.


## GS and Avatar Core (v1.4.0)

The optional avatar subsystem maps the EFES numerical vector into renderer-neutral blend-shape weights and a bounded head-tilt value. `ExpressionSmoother` limits temporal changes. An explicit `VisemeTimeline` can map supplied cue timings into mouth-shape weights; HEA does not infer phonemes from Piper output. The `JsonFileAvatarBackend` writes a compact state snapshot atomically to a user-selected local JSON file, and `godot_project/HEAAvatarReader.gd` shows how a Godot 4.x project can poll that file and apply blend shapes. The bridge does not load an avatar asset, start Godot, render in Python, play audio or communicate over a network. Asset manifests require a specific license identifier and an explicit manual `license_reviewed=True` declaration. See `docs/AVATAR.md` and `docs/GODOT-BRIDGE.md`.


## Local vision input (v1.5.0)

Vision is optional and disabled unless a `VisionBackend` is explicitly injected. `PillowImageLoader` accepts one local PNG, JPEG or WEBP image, rejects symlinks/animated inputs and enforces an 8 MiB input cap, 20-megapixel cap and 2048-pixel maximum dimension by default. It re-encodes a fresh JPEG in memory, removing source EXIF/comment metadata before any model request. Install the optional `vision-image` extra to use it.

`LlamaCppVisionBackend` sends a multimodal `image_url` data URI to a loopback-only llama.cpp `/v1/chat/completions` endpoint. The loaded model must support vision and have its matching multimodal projector. The request contains no tools; proxies and redirects are disabled. `VisionResult` is marked `untrusted=True`; it is not automatically stored in encrypted memory or promoted to identity/EFES facts. Runtime events include metadata only, not the image path, image bytes, prompt or response text. See `docs/VISION.md`.

No remote endpoint, image URL, webcam, background capture, OCR guarantee, facial identification, sensitive-trait inference, automatic avatar selection or autonomous external action is provided by this release.


## I5 AffectiveRepresentation
- Added a reference-based integrated snapshot over explicit appraisal, episode, graph, affect, mood, disposition, motivation and arbitration state.
- Unknown evidence, inferred evidence, missing sources and stale snapshots remain distinct.
- Snapshot is deterministic, immutable and read-only; no source payload or raw text is copied.


## I6 Regulation Engine
- Added a deterministic, proposal-only policy engine with five bounded operation types.
- Every proposal binds an exact target reference/revision, policy version, reason, evidence state, provenance and TTL.
- Reassessment requires fresh event references and a finite budget. The Host must validate and apply any accepted proposal.


## I7 OperationalNeed
- Added fixed metric contracts for resources and task workflow needs.
- Providers must be registered explicitly for the metric types they supply; the registry stores metadata and never invokes provider code.
- OperationalNeed results are scheduling signals only. There is no OS telemetry collection, resource reservation or task execution.
