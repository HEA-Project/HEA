# EFES P10 — Persistence and Lifecycle Management

**Release:** HEA 1.16.0  
**State:** implemented and tested with synthetic data  
**Default:** disabled; no adapter is created implicitly

## Purpose and boundaries

P10 lets an embedding application keep a small, explicitly allowlisted set of
EFES state snapshots across process restarts. It does not persist every EFES
object, event, appraisal payload or internal message. Persisted state remains
computational data; it does not demonstrate subjective feeling or authorize an
action.

The implementation reuses the existing `EncryptedMemoryStore` and keeps the
legacy `EncryptedMemoryAffectPersistence` and `efes-affect-v1` format intact.
No second cryptographic subsystem was introduced.

## Audit findings

- `EncryptedMemoryStore` already provides AES-256-GCM authenticated encryption,
  Argon2id key derivation, AES-GCM associated data bound to database/record/
  version, unique nonces, SQLite WAL with `synchronous=FULL`, transactional
  writes, record history, explicit deletion and encrypted backup.
- `EncryptedMemoryAffectPersistence` stores only one legacy numerical
  `AffectSnapshot` record (`hea.efes.state.v1`, `INTERNAL` sensitivity).
  It updates one record ID and retains versions. It was left unchanged for
  compatibility, and no legacy reader was replaced.
- P2/P3/P4 state contracts already had strict `to_dict`/`from_dict`
  serialization. P10 added credential-free `ProposalInboxEntry` and
  `ProposalInboxSnapshot` serialization for the P7/P8 inbox. The inbox does not
  contain bearer tokens, so no token can be written by these methods.
- P8 reviewer credentials are held only in the Host adapter's RAM grants. They
  are not part of the inbox snapshot and must be reissued after restart.
- There was no pre-P10 persisted schema for the modern P2/P3/P4/P7 state
  families. The P10 envelope is therefore schema version 1; unsupported
  versions fail closed. The only legacy data migration supplied is an explicit,
  non-destructive copy of existing `efes-affect-v1` snapshots.

## Explicit allowlist

`EFESStateKind` defines the complete set of persistable state families:

| Kind | Persisted data | Notes |
|---|---|---|
| `legacy_affect` | `AffectSnapshot` numerical vector, timestamp, source event ID | Compatibility copy; the legacy adapter still owns its original record. |
| `core_affect` | `CoreAffectState` numeric axes, evidence status, confidence and provenance IDs | No raw appraisal payload. |
| `mood` | `MoodState` values, config lineage, revision and bounded source event IDs | No autonomous timer. |
| `emotion_graph` | `EmotionGraph` revisions, episodes, typed components and edges | May contain component values; explicitly opt in. |
| `proposal_inbox` | `ProposalInboxConfig` and credential-free review entries | No bearer credentials, capability IDs or token digests. |
| `sentiment_dispositions` | `SentimentDispositionSnapshot` | Structured target refs, evidence metadata and bounded revision history; only when allowlisted. |
| `affective_representation` | `AffectiveRepresentation` | Derived I5 snapshot with component status and metadata-only summaries. |
| `regulation_result` | `RegulationRunResult` | Versioned I6 proposals and diagnostics; storing a proposal does not approve it. |
| `operational_needs` | `OperationalNeedRunResult` | I7 scheduler signals and diagnostics; no resources are reserved. |

An `EFESStatePersistenceConfig` requires a non-empty `allowed_kinds` tuple.
Callers cannot save or load a kind outside that allowlist. Retention is bounded
to 60–31,536,000 seconds and serialized state to 1,024–1,048,576 bytes.

## Storage contract

`EFESStatePersistence` stores at most one encrypted episodic memory record per
allowlisted kind:

- source: `hea.efes.state.persistence.v1:<kind>`;
- sensitivity: `PRIVATE`;
- tags: `efes`, `state`, `<kind>`, `schema-1`;
- encrypted content: a JSON envelope with exactly `schema_version`, `kind`,
  `saved_at`, `expires_at` and `state`.

The envelope and state are inside the existing AES-GCM ciphertext. Integrity is
checked by GCM authentication, envelope field/version validation and each
state's own strict deserializer. HMAC is used only to derive opaque stable
record IDs; it is not used for encryption or as a substitute for the existing
AES-GCM authentication.

Writes use the memory store's atomic upsert operation inside
SQLite BEGIN IMMEDIATE transactions. First writes use a stable record ID derived with HMAC from
the unlocked database key and the state kind; the state kind is therefore not
encoded in the plaintext SQLite record index. Updates preserve an existing
pre-release P10 record ID, validate its envelope/state before replacement, and
append a new encrypted version. Independent adapters/connections serialize the
read/modify/write transaction through SQLite, so simultaneous first saves
converge on one logical record. A successful receipt is returned only after
the transaction commits.

## Lifecycle and recovery

`EFESStatePersistence` exposes:

- `save(kind, state)` — commit one snapshot and return an
  `EFESStatePersistenceReceipt`;
- `load(kind)` — return the validated state, or `None`; an expired record is
  removed and then treated as absent;
- `delete(kind)` — delete every stored version of that kind;
- `purge_expired()` — explicitly remove all expired allowlisted records;
- `migrate_legacy_affect()` — explicitly copy an existing legacy
  `efes-affect-v1` record into an envelope without modifying the original.

There is no timer, background worker or automatic migration. Expiry and
migration are caller-driven.

The P8 Host adapter accepts an optional `state_persistence` object. When
provided and the allowlist includes `proposal_inbox`:

- Host startup loads and restores the credential-free inbox snapshot before
  marking the module running;
- submit, review and expiry-refresh mutations through the Host adapter are
  written through to encrypted memory;
- a write failure rolls the in-memory mutation back to its pre-operation
  snapshot and raises `ProposalHostPersistenceError`;
- restarting a Host with an incompatible inbox identity/config or a corrupted
  snapshot fails startup instead of silently discarding data.

Direct mutations on `ProposalInbox` bypass the Host adapter and are not written
through. Applications should use the Host or Runtime APIs when persistence is
configured.

## Security properties

- Reviewer bearer tokens, credential digests, grants and capabilities are never
  persisted. `ProposalInboxSnapshot` contains only config, proposals and review
  metadata such as reviewer IDs.
- The allowlist excludes raw affective events, raw observation payloads,
  transcripts, prompts, LLM output and arbitrary memory content.
- Persistence is disabled by default. Constructing an adapter with an explicit
  allowlist is the opt-in. `HEARuntime` requires the explicit
  `efes_state_persistence` injection for the P8 inbox and the separate
  `efes_integration=True` plus `efes_integration_persistence` injection for
  I5–I7 result snapshots.
- Existing file permissions, KDF, nonce and AAD protections are inherited from
  the encrypted memory store.
- No plaintext export API was added; encrypted backups remain the responsibility
  of `EncryptedMemoryStore.backup()`.

## Guarantees and limitations

Guarantees:

- content is encrypted at rest with the existing authenticated store;
- one logical record per kind, with versioned history through the store;
- concurrent first writes through independent current-version adapters converge on a single keyed record ID and are serialized by SQLite;
- expiry and deletion are explicit and supersede stale reads;
- an incompatible or corrupted snapshot fails closed;
- a persistence failure during a Host mutation restores the previous in-memory
  inbox snapshot;
- the legacy affect format and `efes-affect-v1` remain readable.

Limitations:

- SQLite serializes each atomic state write across connections and processes.
  Concurrent writers to the same state kind append versions to one record, but
  independently running Host instances do not merge their separate in-memory
  inbox snapshots; deployments should use one Host owner per inbox/database;
- deletion is not a forensic-erasure guarantee and does not remove backups;
- loss of the passphrase makes the data unrecoverable;
- the envelope has only version 1 today; future schema changes must add an
  explicit migration function and tests;
- no automatic background save, timer, export or migration is provided;
- the P8 proposal inbox and the I8 I5–I7 result adapter are wired into Host/
  Runtime recovery when explicitly registered. Core affect, mood, graph,
  sentiment and legacy snapshots are not automatically attached to stateful
  managers merely because their P10 kinds are allowlisted.

## Tests

`tests/test_efes_persistence.py` covers allowlist validation and the original
P10 state types; `tests/test_efes_integration.py` adds encrypted I5–I7 state
round trips and Host recovery. The combined suite covers all nine persistable
state kinds, encryption at rest, repeated writes, deletion, expiry/purge, wrong
passphrase, closed-store failures, failed writes, oversized states, unknown
envelope/state versions, corrupt ciphertext, duplicate-record detection,
explicit legacy migration, inbox snapshot round trips and capacity checks, Host
restart recovery, credential re-issuance, write-failure rollback, compatibility
with pre-release P10 record IDs, concurrent first writes from independent
SQLite connections, absence of credentials in persisted data and absence of
storage when disabled.

These are software-integrity tests with synthetic fixtures. They do not
establish psychological validity or production security certification.



## I8 result integration

The Host's optional `efes.integration` module restores only the I5–I7 kinds
that are explicitly in the P10 allowlist. It saves an incoming immutable result
before updating its in-memory latest-state view and publishing a metadata-only
event. If the encrypted write fails, it does not accept the new state or emit
the event. If event delivery fails after acceptance, the committed state is
retained and the receipt reports the delivery failure.

An identical snapshot is idempotent and does not append another P10 version or
republish the event. Startup restoration does not replay old events. See
[EFES I8 Host Integration](EFES-I8-HOST-INTEGRATION.md).
