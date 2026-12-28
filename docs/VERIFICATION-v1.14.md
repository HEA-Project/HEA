# HEA v1.14.0 — Verification Report

**Release:** 1.14.0 — EFES P8 Host Integration  
**Runtime tested:** Python 3.14.10  
**Dedicated suite:** 16/16 passed in 0.046 s  
**Final full regression suite:** 636/636 passed in the HEA 1.15.0 final tree

## P8 integration coverage

The dedicated suite verifies:

1. Host module registration, startup, health and shutdown.
2. Registration is restricted to pre-start and one inbox per Host.
3. Submit/read/review require a running Host.
4. A fabricated bearer token is rejected.
5. A valid token authorizes only the review operation.
6. Revoked credentials are rejected.
7. Reviewer credential TTL and registry capacity bounds.
8. Expired reviewer credentials are rejected.
9. Metadata-only events omit tokens and raw appraisal payloads.
10. Expiry uses the Host-owned clock and emits aggregate metadata.
11. A proposal at its TTL boundary becomes EXPIRED, not ACKNOWLEDGED.
12. Shutdown revokes reviewer credentials and disables the adapter.
13. The adapter exposes no ACP, execute or action-approval method.
14. The HEARuntime facade can register, submit, list and review proposals.
15. The injected Host clock is also passed into PermissionGate expiry checks.
16. Permission grants, review authorization and revocation are hash-chain audited when an audit sink is configured.

## Security boundaries

The credential is a short-lived bearer token. HEA validates token possession and applies a PermissionGate capability with an exact subject/action/resource scope. A trusted embedding application must authenticate its own user and protect token delivery; external account authentication, MFA and OIDC are not included.

Permission decisions are durably hash-chain logged only when the Host is configured with a HashChainAuditLog. Proposal inbox entries themselves remain in RAM and are not an audit archive.

## Result

- P8 targeted suite: 16 passed, 0 failures, 0 errors.
- Final project regression suite: 636 passed, 0 failures, 0 errors.
- P8 runtime integration was exercised through both Host directly and HEARuntime.
- The final HEA 1.15.0 wheel passed an isolated import and Host lifecycle smoke test.
