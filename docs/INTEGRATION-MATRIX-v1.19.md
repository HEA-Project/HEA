# HEA v1.19.0 — Integration Matrix

**Release:** 1.19.0 — EFES P12 Research Review and P13 Host Execution Boundary  
**Runtime status:** software phases P0–P13 are implemented. P12 is a research/protocol milestone, not empirical psychology validation.

| Component | State | Notes |
|---|---|---|
| P0 Contracts | Implemented | Typed events, appraisal, evidence and provenance. |
| P1 Appraisal Engine | Implemented | Structured evaluation, registered evaluators and UNKNOWN propagation. |
| P2 Emotion Episode | Implemented | Immutable episodes and legal lifecycle transitions. |
| P3 Emotion Graph | Implemented | Versioned graph snapshots and typed relations. |
| P4 Core Affect / Mood | Implemented | Explicit dimensional projection and caller-driven dynamics. |
| P5 Motivational Tendencies | Implemented | Bounded, non-executable proposals. |
| P6 Arbitration | Implemented | Explicit policy and deterministic proposal arbitration. |
| P7 Proposal Inbox | Implemented | Review metadata, bounded capacity and deduplication. |
| P8 Host Integration | Implemented | Host lifecycle and reviewer capabilities for the proposal inbox. |
| P9 Synthetic Evaluation | Implemented | Nine synthetic scenarios; software invariants only. |
| P10 Persistence | Implemented | Encrypted allowlisted snapshots, atomic upserts, credential-free inbox restore. |
| P11 Concurrency | Implemented | In-process locks, transactional Host mutations and bounded stress runner. |
| P12 Scientific Review | Completed | Literature review, dataset register and A/B/C evaluation protocol. No public dataset benchmark or human-subject study executed. |
| P13 Authorization Boundary | Implemented | Host-owned fixed-handler registry, exact-scope one-shot approvals, expiry, automatic expired-grant pruning, revocation and mandatory hash-chain audit. |
| Multi-Host inbox/approval merge | Not implemented | Each Host owns its in-memory registry; no distributed replay ledger or shared action queue. |
| Identity provider / MFA / confirmation UI | Not implemented | The application must authenticate the approver and obtain consent for the exact request. |
| OS process isolation for handlers | Not implemented | Registered callbacks are trusted in-process code, not a sandbox. |
| General shell/eval or arbitrary dynamic code | Not implemented | No shell, eval, subprocess or user-path module loading is exposed. |
| Exactly-once external side effects | Not guaranteed | Approval is at-most-once for dispatch attempts; handlers need idempotency and reconciliation. |
| Empirical psychological validation | Not performed | Synthetic tests and benchmark labels do not establish construct validity, subjective experience or consciousness. |

## P12 research artifacts

- spec/EFES/RESEARCH-REVIEW-P12.md — theory and evidence synthesis.
- spec/EFES/DATASET-REGISTER-P12.md — GoEmotions, EmoBank, MELD and IEMOCAP.
- docs/EFES-SCIENTIFIC-EVALUATION-P12.md — tiered evaluation protocol.
- No public datasets were acquired or used to train/calibrate EFES in P12.

## P13 implementation artifacts

- src/hea/security/execution.py — ExecutionRequest, credential and allowlisted dispatcher.
- src/hea/core/host.py — registration, approval, execution and lifecycle integration.
- src/hea/runtime/application.py — HEARuntime facade methods.
- tests/test_execution_boundary.py — P13 regression suite.
- docs/EFES-EXECUTION-BOUNDARY.md — flow, threat model, operating constraints and API example.

## Dispatch and lifecycle semantics

Only trusted application code can register a fixed handler, and only before Host startup. Host startup seals the registry. The application layer must authenticate the approver and confirm the exact request before passing human_confirmed=True. The boundary creates an exact action/resource capability with short expiry and a one-shot bearer credential. Payload and token are omitted from audit records.

Dispatches are serialized per Host boundary, so one registered handler runs at a time. Shutdown blocks new dispatches, waits for an in-flight handler and revokes pending approvals. A non-terminating synchronous handler can delay shutdown. A failed dispatch or audit must not permit replay. This provides at-most-once dispatch attempts, not a transaction across arbitrary external systems.

## Deployment constraints

- Use one Host owner for each inbox/action boundary; distributed coordination is absent.
- Keep the audit log in a private Host-controlled directory and protect its backups.
- Keep registered handlers narrow, quick and trusted. Validate every payload at the handler boundary.
- Implement identity authentication, MFA and human confirmation in the application before creating an approval.
- Do not register command interpreters or handlers that evaluate arbitrary text.
