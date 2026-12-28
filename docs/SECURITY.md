# Security baseline — HEA v0.2

## Default-deny policy

No operation is allowed without a matching active capability for the exact subject, action and resource. A capability may expire and may be revoked. Wildcards and implied permissions are prohibited.

## Capability lifecycle

1. Host authority constructs a capability with an explicit scope and optional expiry.
2. The gate records the grant before making it active.
3. Each request is checked against active, non-revoked, non-expired capabilities.
4. The result is audited before an ALLOW is returned.
5. Revocation is audited before the capability is marked revoked.
6. If the audit backend fails, grants and authorization decisions fail closed.

## Audit record contents

Only actor, action, decision, resource identifier, reason, timestamp and hash-chain metadata are stored. Callers MUST NOT place secrets, full private prompts, authentication tokens or private memory payloads in these fields. Resource identifiers should be redacted where necessary.

## Hash-chain limitations

SHA-256 chaining makes edits to existing records detectable as long as the trusted chain remains intact. It does not provide confidentiality, non-repudiation, external timestamping or protection from complete log replacement by a privileged attacker. Production deployments should export signed checkpoints to a separate trusted system.

## Local file handling

Encrypted memory databases and the security audit log reject parent directories that are group-writable or world-writable. File opens use no-follow semantics where the operating system provides them, and sensitive files are restricted to owner read/write permissions. Keep these files in directories controlled by the account running HEA; do not place them directly in shared temporary directories.

Audit records are bounded to 8 KiB per line. This bounds the memory required to parse one record, but it does not rotate or cap the total history file size. Deployments that produce long-lived audit histories should implement an explicit archival and retention policy.

## In-process trust boundary

PermissionGate and Host are Python objects in the same process. Their public methods and Python-level private attributes are not an isolation boundary against malicious code that can execute inside the process. Only register trusted modules. The authorized_by="host" convention is not cryptographic proof of caller identity. A hostile module requires process or OS isolation, not additional Python naming conventions.

## Non-goals

The code does not implement an OS sandbox, isolate Python modules, protect against a hostile local administrator or provide persistent capability storage. Do not use it as the sole security boundary for real-world sensitive actions.
