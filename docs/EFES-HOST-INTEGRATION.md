# EFES P8 — Host Integration

**Release:** HEA 1.14.0  
**Module ID:** \`efes.proposal_inbox\`  
**State:** implemented

## Architecture

P8 connects the P7 proposal inbox to the actual HEA Host module lifecycle and the \`HEARuntime\` facade. The Host registers the adapter before startup, registers its event contracts, starts it with the module manager and stops it during Host shutdown.

The adapter exposes only four review-oriented operations: submit an arbitration result, list inbox entries, record a review state and refresh expired proposals. It does not construct ACP candidates or call ACP, tools, commands, LLMs or external action handlers.

## Reviewer authorization

The Host issues a short-lived, high-entropy bearer credential for one reviewer ID and one inbox. Internally, the adapter stores only a SHA-256 digest of the token and grants the Host's \`PermissionGate\` a capability scoped to:

- subject: the configured reviewer ID;
- action: \`efes.proposal.review\`;
- resource: \`efes.proposal-inbox:<inbox_id>\`;
- expiry: bounded to at most 24 hours.

The permission gate checks the exact scope on every review. Credentials can be revoked; the adapter revokes outstanding grants on shutdown. Capacity is limited to 64 active reviewer credentials. Tokens are omitted from the credential's string representation and never appear in runtime events.

**Authentication boundary:** this is bearer-token possession authentication, not a complete human identity provider. The trusted application that calls the Host's reviewer-grant operation is responsible for authenticating its user and delivering the token over an authenticated, confidential channel. OIDC, SSO, MFA, account sessions and a network-facing authentication server are not part of this release. A reviewer ID is an application-provided identifier; HEA does not independently prove a person's civil identity.

The reviewer-grant methods are administrative Host-owner APIs. They must not be exposed as unauthenticated user or LLM tools.

## Host-owned time

Submission time, review time, reviewer-token expiry checks and expiry refreshes use the Host adapter's clock. Callers cannot backdate a review to make an expired proposal appear current. A clock injection point exists only for trusted deterministic tests; production code should use the default UTC system clock.

## Events and audit

The module registers metadata-only event contracts:

- \`efes.proposal.submitted\`
- \`efes.proposal.reviewed\`
- \`efes.proposal.expired\`

Events contain counts, opaque IDs, status and timestamps. They do not contain bearer tokens, raw appraisal payloads or proposal bodies. Event delivery is best-effort after the in-memory state transition; the inbox does not roll back a committed review if a subscriber is unavailable.

Capability grants and review authorization decisions are written through \`PermissionGate\` when the Host is configured with a \`HashChainAuditLog\`. Configure audit logging according to the deployment's security policy. Event-bus delivery is not a durable audit store.

## Runtime use

\`\`\`python
from hea.efes import ProposalInbox, ProposalInboxConfig, ProposalReviewStatus
from hea.runtime import HEARuntime

inbox = ProposalInbox(
    ProposalInboxConfig(
        inbox_id="inbox:main",
        version="1",
        accepted_policy_ids=("policy:review",),
        max_pending=64,
    )
)

runtime = HEARuntime(config, proposal_inbox=inbox)

# Trusted application / Host-owner code only.
credential = runtime.grant_proposal_reviewer(
    "reviewer:account-42",
    ttl_seconds=1800,
)

await runtime.start()

receipt = await runtime.submit_proposals(arbitration_result)
pending = runtime.list_proposals(status=ProposalReviewStatus.PENDING)

if pending:
    await runtime.review_proposal(
        pending[0].tendency_id,
        credential=credential,
        status=ProposalReviewStatus.ACKNOWLEDGED,
    )

await runtime.stop()
\`\`\`

The \`config\` and \`arbitration_result\` values above are supplied by the embedding application. The example deliberately does not turn a review result into an ACP request.

## Limitations

- The inbox and credential registry are in-memory; process restart loses them.
- Expiry refresh is explicit, not a daemon or timer.
- There is no external identity provider, MFA or network authentication server.
- There is no durable proposal history. Configure the Host audit log for permission decisions; it does not persist inbox contents.
- \`ACKNOWLEDGED\`, \`DISMISSED\` and \`DEFERRED\` are review metadata only.
- No ACP adapter, execution approval or action dispatcher is implemented.


## I8 — I5–I7 result integration

HEA 1.27.0 adds a separate, opt-in `efes.integration` Host module for
AffectiveRepresentation, RegulationRunResult and OperationalNeedRunResult.
It publishes metadata-only events and optionally restores/writes snapshots
through the explicit P10 allowlist. It does not alter the P8 motivational
proposal review inbox or authorize execution. See
[EFES I8 Host Integration](EFES-I8-HOST-INTEGRATION.md).
