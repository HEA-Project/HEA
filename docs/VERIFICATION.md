# Verification record — HEA v0.5.0

## Scope

This record covers source tests, encrypted-store integration tests, packaging and install checks in the build environment. It does not claim target-laptop throughput or a third-party cryptographic audit.

## Required tests

- Wrong passphrase is rejected without exposing key material.
- Ciphertext tampering is rejected by AES-GCM authentication.
- Record content and metadata do not appear as plaintext in the SQLite database/WAL.
- Nonces are unique within the database.
- Version history, filtered retrieval and updates are consistent.
- Backups are consistent encrypted SQLite databases and can be reopened.
- Forget removes active versions but documentation disclaims backup/snapshot/SSD forensic erasure.
- Database files are created/restricted to mode 0600 on POSIX.
- Existing files are never overwritten during create/backup.
- All v0.1–v0.4 tests continue to pass.

## Results

- Source tests: **103 passed** in the build environment.
- Syntax compilation: passed for all source and test modules.
- Host CLI version and configuration check: passed.
- Memory CLI help: passed.
- Wrong passphrase: rejected.
- Record ciphertext modification: rejected by AES-GCM authentication.
- Plaintext marker scan: no test record payload found in database/WAL files after close.
- Version history, filtered retrieval, backup/restore and active-record deletion: passed.
- Database creation mode: owner-only (0600) on the POSIX build environment.
- Wheel build/install and encrypted-memory API smoke test: pending final packaging run.

## Not measured or audited

- Argon2id unlock latency on the target laptop.
- Recovery-key workflow and key rotation.
- Independent cryptographic audit or penetration test.
- Physical erasure from backups, snapshots, SSD remapped blocks or other copies.
- Full integration into host lifecycle, LLM retrieval or automatic consolidation.

## Status

- Source tests: passed in the build environment.
- Target laptop: not run; Remote Desktop Commander is offline.
- Cryptographic settings: use established libraries; parameters remain provisional pending target measurement.
