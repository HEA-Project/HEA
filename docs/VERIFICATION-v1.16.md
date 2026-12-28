# HEA v1.16.0 — Verification Report

**Release:** 1.16.0 — EFES P10 Persistence and Lifecycle Management  
**Runtime:** Python 3.14.10 on Arch Linux  
**P10 dedicated suite:** 39/39 passed  
**Encrypted memory-store suite:** 30/30 passed  
**EFES P9 synthetic evaluation:** 9/9 passed  
**Full test suite:** 690/690 passed in 7.377 s  
**Compilation:** compileall passed for src, tests, scripts and scanv.py.

## P10 verification

- All five allowlisted state families round-trip through the existing AES-256-GCM/Argon2id memory store.
- Envelope and state schemas reject unknown versions, malformed fields and corrupted ciphertext.
- Expiry, explicit deletion, purge, retention and maximum serialized-state size are covered.
- Explicit legacy affect migration copies the old efes-affect-v1 snapshot without modifying the original.
- Pre-release P10 record IDs are retained when their snapshots are next updated.
- Two independent EncryptedMemoryStore connections are synchronized so both P10 adapters observe an empty state before saving. Both saves complete against one HMAC-derived stable record ID, with versions 1 and 2 and no duplicate logical records.
- Host restart restores the credential-free proposal inbox; reviewer bearer credentials are not persisted and must be re-issued.
- A persistence failure during a Host inbox mutation rolls back the in-memory change.

The concurrency regression verifies atomic state writes across independent SQLite connections. It is not a broad stress benchmark and does not implement merging of separate in-memory inbox snapshots held by multiple simultaneously running Hosts. Use one Host owner per inbox/database. Broader concurrency and stress tooling remains assigned to P11.

## Full-suite results

- PYTHONPATH=src:.test-deps python3 -m compileall -q src tests scripts scanv.py — passed.
- PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -v — 690 passed, 0 failures, 0 errors.
- PYTHONPATH=src:.test-deps python3 scripts/evaluate_efes.py — 9 scenarios passed, 0 failed.

These are deterministic software tests with synthetic fixtures. They do not establish psychological validity, human emotional experience, clinical performance or consciousness.

## Non-fatal test warnings

The successful full-suite run emitted ResourceWarnings that did not fail tests:
three HTTPError cleanup warnings in LLM transport tests (synthetic 302, 503 and
500 responses), and one unclosed SQLite connection warning during
test_turn_controller_publishes_metadata_and_interrupt_flag in the Runtime
suite. These are recorded as test-fixture/resource-cleanup follow-up work and
were not changed as part of P10.

## Wheel artifact

- File: dist/hea-1.16.0-py3-none-any.whl
- Size: 158,323 bytes
- SHA-256: 73fa59c833ff58d224a957d898c89dec8d34824e83683a0cd4366ce464f713ab
- Metadata reports version 1.16.0 and the declared runtime dependencies.
- The wheel was imported directly from its archive path. A temporary encrypted SQLite database was created, an EFES snapshot was saved and restored successfully, and the P10 public API imports passed.

## Local static scan

scanv.py . --min-severity INFO --json inspected 824 text files, 11 archives and 632 text files within archives. It reported two dependency notices:

- DEP002 LOW: no common dependency lockfile is present.
- DEP001 INFO: the local scan does not query vulnerability databases.

The scanner is heuristic; this result is not a CVE audit. A lockfile and a separate current dependency-advisory audit remain outstanding.

## Release scope and limitations

P10 persistence is disabled by default. Host/Runtime lifecycle recovery is wired automatically for the credential-free proposal inbox. Core affect, mood, emotion graph and legacy snapshots can be saved and loaded through the adapter, but their owning state managers are not automatically restored by HEARuntime in this release. No ACP/action execution, background persistence, automatic migration, empirical calibration or human-subject evaluation was added.
