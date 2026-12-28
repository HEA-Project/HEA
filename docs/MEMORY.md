# HEA encrypted memory subsystem v0.5.0

## Cryptographic construction

- Password KDF: Argon2id, version 19, through `argon2-cffi`.
- Default KDF profile: time_cost=3, memory_cost=65536 KiB, parallelism=1, output=32 bytes.
- Encryption: AES-256-GCM through PyCA cryptography.
- Nonce: 96-bit random value, registered uniquely in the SQLite database for this key/database.
- AAD: database ID, record ID and version, so row metadata cannot be swapped without authentication failure.
- SQLite: WAL journal, FULL synchronous mode, foreign keys enabled and secure_delete enabled.
- Key check: fixed sentinel authenticated under the derived key. No password verifier or cleartext password is saved.

The cryptography documentation explains that AES-GCM authenticates associated data and warns that nonce reuse with a key compromises security. Argon2-cffi documents Argon2id as the hybrid mode intended for password-derived secrets. See the official links in `README.md`.

## Database layout

- `metadata`: schema version, database UUID, KDF parameters, salt and encrypted key-check record.
- `nonce_registry`: nonce values reserved under this database key.
- `encrypted_records`: opaque record ID, version, nonce and ciphertext only.

All semantic data (kind, content, source, timestamps, confidence, importance, sensitivity and tags) resides inside the encrypted JSON payload. IDs and versions remain visible for lookup and history.

## API

- `EncryptedMemoryStore.create(path, passphrase, kdf=...)`
- `EncryptedMemoryStore.open(path, passphrase)`
- `store.add(kind, content, source=..., confidence=..., importance=..., sensitivity=..., tags=...)`
- `store.get(record_id, version=None)`
- `store.history(record_id)`
- `store.update(record_id, content, ...)`
- `store.list_records(kind=None, query=None, limit=100)`
- `store.forget(record_id)`
- `store.backup(destination)`

The `query` parameter is case-insensitive substring matching. It is not semantic/vector search. Working memory remains an in-RAM concern and is not persisted by this module.

## Operational cautions

1. Do not log, print or store the passphrase in source/config files.
2. Loss of the passphrase means loss of data access; this version has no recovery key or key rotation.
3. File permissions are set to owner-only (0600); parent directory permissions still depend on the selected path.
4. Data deletion in the active database is not a promise of forensic erasure and does not delete old encrypted backups.
5. SQLite WAL, shared-memory files and backups are protected by restrictive file permissions. The content in SQLite pages remains encrypted.
6. This module is not yet integrated into the host's automatic consolidation or LLM flow. Callers must explicitly unlock and pass the store to authorized code.
7. KDF defaults are provisional and should be benchmarked on the target machine. KDF metadata is range-checked before memory allocation.
