# HEA v1.14.0 — Integration Matrix

**Release:** 1.14.0 — EFES P8 Host Integration  
**Runtime status:** P7 inbox is now an optional Host-managed module and HEARuntime feature.

| Component | State | Notes |
|---|---|---|
| P0 Contracts | Implemented | Versioned event, appraisal, provenance and modulator contracts. |
| P1 Appraisal Engine | Implemented | Structured, schema-driven appraisal; UNKNOWN is retained. |
| P2 Emotion Episode | Implemented | Immutable episode records and legal lifecycle transitions. |
| P3 Emotion Graph | Implemented | Immutable revisions and typed episode/component relations. |
| P4 Core Affect / Mood | Implemented | Configured valence/arousal projection and caller-driven mood dynamics. |
| P5 Motivational Tendencies | Implemented | Non-executable, bounded motivational proposals. |
| P6 Arbitration | Implemented | Explicit conflict policy and selected/suppressed/expired results. |
| P7 Proposal Inbox | Implemented | Allowlisted, bounded RAM inbox with review states. |
| P8 Host Integration | Implemented | Host lifecycle module, Runtime facade, reviewer bearer credentials and exact-scope capabilities. |
| Reviewer account identity | Application responsibility | Host validates bearer-token possession; no OIDC/SSO/MFA provider is bundled. |
| Permission audit | Configurable | PermissionGate uses HashChainAuditLog when configured; event delivery is not durable audit. |
| Inbox persistence | Not implemented | Entries and credential digests are RAM-only; process restart clears them. |
| P9 Evaluation | Next release | Synthetic regression matrix is part of HEA 1.15.0. |
| ACP/action adapter | Not implemented | P8 cannot execute or approve actions. |
| Legacy EFES | Unchanged | Legacy efes-affect-v1 remains separate. |

## P8 authority boundary

- The Host owns module registration, lifecycle and the clock used for proposal submission/review expiry.
- Reviewer credentials are short-lived bearer tokens scoped to one reviewer ID and one inbox.
- PermissionGate authorizes exact subject/action/resource triples and revokes grants on shutdown.
- Review states describe inspection only; they do not grant capabilities or create ACP candidates.
- Event payloads contain only opaque IDs, status, counts and timestamps.
- The inbox is optional and RAM-only. No background worker or timer is started.
