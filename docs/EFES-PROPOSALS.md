# EFES P7 — Proposal Review Inbox

**Introduced:** HEA 1.13.0  
**Host lifecycle integration:** HEA 1.14.0  
**State:** implemented

## Purpose

P7 provides a bounded, in-memory inbox for selected \`ArbitrationResult\` proposals. It is a review queue, not a task queue, planner, permission system or action dispatcher.

\`ProposalInboxConfig\` requires a non-empty allowlist of arbitration policy IDs and limits pending entries to 1–256. Submissions preserve policy and tendency lineage, reject invalid lineage, classify expired proposals, handle duplicate tendency IDs idempotently and preflight capacity before mutating the inbox.

## Review states

- \`PENDING\`: awaiting inspection.
- \`ACKNOWLEDGED\`: a reviewer recorded that the proposal was inspected.
- \`DISMISSED\`: a reviewer dismissed it.
- \`DEFERRED\`: a reviewer postponed inspection.
- \`EXPIRED\`: the proposal TTL elapsed before review or during an explicit expiry refresh.

\`ACKNOWLEDGED\` is not consent, approval, permission or authorization. No state in this module grants a capability or causes an action.

## Runtime characteristics

The inbox is RAM-only, bounded and caller-driven. It does not run a timer or background worker, write to encrypted memory, create ACP candidates or execute commands. Its contents disappear when the owning process stops.

The P7 data model remains usable independently. HEA 1.14.0 adds an optional Host-owned lifecycle adapter; see [EFES Host Integration](EFES-HOST-INTEGRATION.md).

## Public API

The P7 contracts are exported from \`hea.efes\`:

- \`ProposalInbox\`
- \`ProposalInboxConfig\`
- \`ProposalInboxEntry\`
- \`ProposalInboxSubmission\`
- \`ProposalReviewStatus\`
- \`ProposalInboxError\`

The Host adapter and reviewer credential are defined in \`hea.efes.host\`.
