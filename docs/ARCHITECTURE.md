# HEA v0.2 — Architecture notes

## Host authority

The host controls lifecycle, module event contracts, permission decisions and access to the event bus. Event contracts are registered during construction and sealed at startup. The event bus rejects unregistered event types when a registry is attached.

## Contracts

An event contract pins an event type and schema version, required fields, optional fields, exact Python field types, whether extra fields are allowed and a maximum serialized payload size. `bool` is not accepted as `int` implicitly. Payloads must be JSON serializable.

## Capabilities

A capability is an exact tuple of subject, action and resource, optionally with an expiry. Wildcards are not accepted. The permission gate denies by default, supports revocation and writes ALLOW/DENY records to the audit log when configured. Capabilities are held in memory and disappear when the host process exits.

## Audit chain

Each audit line is canonical JSON with a `previous_hash` and SHA-256 `record_hash`. Appends use `O_APPEND`, restrictive file mode, and `fsync`. The verifier detects changes, reordering and malformed entries. It is a tamper-evidence mechanism, not a write-once store or protection against an attacker who can replace the complete file.

## Process trust boundary

The current code is a single-process prototype. A capability gate does not stop arbitrary malicious Python code running in the same interpreter. Untrusted modules must not be loaded. OS account separation and sandboxing are required before executing untrusted code or external content processors.
