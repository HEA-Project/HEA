# EFES P11 — Concurrency and Stress Verification

**Release:** HEA 1.17.0
**Status:** implemented and tested with synthetic fixtures
**Execution model:** thread-safe in-process state plus serialized async Host operations

## Scope

P11 hardens shared mutable EFES state where one process may have concurrent threads or async callers. It does not change EFES appraisal, mood, graph or arbitration mathematics, and does not add action execution.

## Synchronization model

### ProposalInbox

A re-entrant thread lock protects every compound operation that reads or mutates the internal entry map:

- submit: deduplication, pending-capacity calculation and insertion are one critical section;
- review: only one caller can transition a PENDING entry;
- expiry: iteration and terminal-state updates are atomic with respect to other inbox calls;
- get/list/snapshot: readers receive a consistent view of immutable entries;
- restore: candidate snapshot validation occurs before an atomic replace/populate decision.

Operations are linearizable within one ProposalInbox object in one process.

### Host adapter

The adapter uses an asyncio operation lock to serialize lifecycle and asynchronous mutations: start, stop, submit, review and expiry refresh. A thread lock protects the compound state/checkpoint transaction so synchronous readers cannot observe a mutation before its encrypted checkpoint has committed or rolled back.

The reviewer grant registry has its own re-entrant lock. Grant, revoke, expiry pruning, lookup and authorization cannot race on the registry. PermissionGate retains its own lock and deny-by-default behavior.

Lock ordering is transaction → state/grant registry → PermissionGate. Host event publication occurs after the in-memory mutation and optional durable checkpoint; the adapter operation lock remains held until the corresponding event attempt completes.

### Legacy affect engine and persistence

AffectEngine serializes update and decay operations around its shared state snapshot and optional persistence write. EncryptedMemoryAffectPersistence serializes its own adapter operations and uses the memory store's atomic upsert with a keyed stable ID for a new record. Existing pre-P11 random record IDs are reused when found.

P10 EFESStatePersistence already serializes per-adapter operations and uses the same atomic upsert mechanism. Independent current-version adapters connected to the same database converge on one version history through SQLite transactions.

## Immutable components

EmotionGraph, MoodState, appraisal contracts, motivational tendencies and arbitration results are immutable value objects or caller-driven pure computations. They do not gain internal locks in P11; callers create a new revision/value rather than mutate shared instances.

## Stress runner

Run from the project root:

PYTHONPATH=src:.test-deps python3 scripts/stress_efes.py

Example with explicit load:

PYTHONPATH=src:.test-deps python3 scripts/stress_efes.py --workers 16 --rounds 64 --capacity 64 --output logs/efes-stress-v1.17.json

The runner has bounded inputs: workers 2–64, rounds 1–1000 and inbox capacity 1–256. It verifies:

1. concurrent duplicate submission results in one entry and idempotent duplicate receipts;
2. concurrent unique proposals never exceed pending capacity and readers see valid snapshots;
3. competing reviewers yield one accepted terminal transition;
4. independent SQLite connections append all encrypted snapshots to one record ID with a contiguous version history.

The JSON report is written atomically. All input is synthetic and local; the runner does not contact external services.

## Guarantees and limitations

- Thread-safe operations apply to callers sharing one object inside one process.
- The Host adapter serializes its own async workflows; it does not coordinate two separate Host instances.
- SQLite transactions serialize storage writes across connections/processes, but they do not merge independent in-memory ProposalInbox snapshots.
- Deployments should use one Host owner per inbox/database. Multi-Host leader election, distributed locks and conflict-free inbox merging remain out of scope.
- This is not a general-purpose stress benchmark, process-isolation boundary or proof against all scheduler/interpreter/platform combinations.
- P11 does not add ACP, tools, external actions, automatic appraisal or background workers.
