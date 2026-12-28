# HEA — EFES P13: Host Authorization and Execution Boundary

**Implementation release:** HEA 1.19.0  
**Scope:** separate motivational proposals and review metadata from externally meaningful actions.

## 1. Security objective

EFES remains a non-authoritative subsystem. It may calculate and propose a MotivationalTendency; the arbitrator may select a proposal; the inbox may record that a reviewer inspected it. None of these objects grants permission or invokes code.

P13 introduces an optional Host-owned dispatch boundary for application-defined, trusted handlers. The boundary is not an agent shell, general-purpose command runner, dynamic plugin loader or arbitrary Python execution service.

## 2. Explicit flow

~~~text
EFES tendency
    |
    v
ArbitrationResult (selected / suppressed / expired)
    |
    v
ProposalInbox (PENDING / ACKNOWLEDGED / DISMISSED / DEFERRED)
    |                         |
    |                         +-- review state is metadata only
    v
Trusted application creates ExecutionRequest
    |
    v
Host application authenticates approver and presents exact request
    |
    v
Host.approve_execution_request(human_confirmed=True)
    |
    v
PermissionGate exact action + exact resource + expiry
    |
    v
One-shot approval credential
    |
    v
Host.execute_approved_request(...)
    |
    v
Pre-registered trusted callable (no shell/eval)
    |
    v
Metadata-only hash-chain audit
~~~

The trusted application is responsible for authenticating the approver, presenting the exact action/resource/payload summary and setting human_confirmed=True only after the human explicitly confirms that exact request. The boolean is an assertion from that trust layer; this library does not provide account authentication, an MFA provider, a UI prompt or identity verification.

## 3. Request contract

ExecutionRequest is immutable and includes:
- requester identifier;
- exact action identifier and exact resource scope;
- JSON-only payload, frozen after validation;
- generated or caller-supplied request identifier;
- aware UTC creation time and bounded TTL;
- SHA-256 fingerprint over request metadata and canonical payload.

Bounds in this implementation:
- payload <= 16 KiB;
- request TTL 1–600 seconds;
- approval TTL 1–300 seconds;
- at most 128 pending approvals (expired entries are pruned and their capabilities revoked before capacity is checked);
- at most 10,000 distinct request IDs per Host lifetime.

Wildcards are rejected. Payloads with non-JSON values, NaN/Infinity, non-string object keys or excessive size are rejected.

## 4. Handler registry

The application registers fixed Python callables before Host startup using register_execution_handler(action, handler). Registration is exact, duplicate names are rejected, and the registry is sealed during Host startup.

A handler receives a read-only mapping of the validated JSON payload. It may be synchronous or asynchronous. The framework never interprets a string as a shell command, imports a module from a user-supplied path, evaluates code or creates a subprocess. Handler correctness and side effects remain the responsibility of the trusted application.

Blocking synchronous handlers can block the event loop; long-running work should be delegated by the trusted application to its own bounded worker mechanism. There is no built-in handler deadline, and a non-terminating handler can delay Host shutdown. Handler code is in-process and trusted.

## 5. Authorization sequence

1. Host must be RUNNING.
2. The action must have a registered handler.
3. Trusted application confirms the exact request with an authenticated human and passes human_confirmed=True.
4. An exact-scope, short-lived Capability is issued to the approver.
5. An audit record is committed before a credential is made available.
6. The credential is bound to request ID, SHA-256 request fingerprint, approver ID and expiry.
7. Execute checks the exact request, authorizes the capability and consumes the approval before dispatch.
8. Capability is revoked; dispatch and result/failure metadata are audited.
9. Replay, expiry, revocation, altered payload/action/resource and unknown actions are denied. Host shutdown blocks new dispatch and waits for an in-flight handler to finish before closing the boundary.

The approval is at-most-once for dispatch attempts. It does not promise exactly-once external side effects. A handler might perform an external side effect and then fail or the process might stop before completion is audited. Such cases require idempotency keys and reconciliation in the handler's external system.

## 6. Audit and sensitive data

Execution requires a configured HashChainAuditLog. If it is unavailable, approval or dispatch fails closed. Records contain action, approver, exact resource, request ID and request digest. They do not contain the bearer token or request payload.

The hash chain provides tamper evidence for the recorded sequence; it is not an immutable remote ledger and does not protect against an attacker with sufficient control to rewrite the file and its anchor. Keep the audit path in a host-controlled private directory and secure backups separately.

## 7. Threat model and mitigations

| Threat | Control | Remaining limitation |
|---|---|---|
| EFES/LLM proposes an unapproved action | No execution API in EFES or proposal inbox; handler registration belongs to trusted Host-owner code | Same-process Python is not an isolation boundary |
| Prompt/payload injection | JSON data only; no shell string parsing or dynamic evaluation | Trusted handler must validate business semantics of its fields |
| Scope escalation | Exact action/resource, no wildcards, bounded capabilities | App must choose correct resource naming and handler semantics |
| Approval replay | Request fingerprint, bearer hash, one-shot consumption, request-ID lifetime set | No distributed/restart-safe replay registry |
| Stale approvals | Short TTL, expiry checks, revocation and shutdown cleanup | Wall-clock discipline remains a Host responsibility |
| Audit tampering or outage | Hash-chain verification; fail closed on required audit failure | A local administrator/root can alter the whole file and anchor |
| Handler failure | Credential consumed before invocation; failure metadata logged | External side effect could have occurred before failure |
| Untrusted handler code | Only explicit pre-registered handlers; registry sealed | Same-process registered code is trusted, not sandboxed |
| Concurrent replay | Lock protects validation and consumption before handler dispatch | Distributed multi-Host coordination is not implemented |

## 8. Explicit non-goals

P13 does not implement:
- shell, terminal, browser, filesystem or network tools;
- a general exec, eval, subprocess or dynamic-import handler;
- built-in external integrations;
- an identity provider, authentication, MFA or human-confirmation user interface;
- process/container/OS sandboxing for handlers;
- distributed lock, shared approval ledger or multi-Host replay prevention;
- exactly-once external side effects;
- automatic execution from ACKNOWLEDGED or any other proposal review state;
- persistent approvals or credentials across restart.

## 9. API example

~~~python
from hea.core import HEAConfig, Host
from hea.security import ExecutionRequest, HashChainAuditLog

host = Host(
    HEAConfig(),
    audit_log=HashChainAuditLog("/secure/private/hea-audit.jsonl"),
)

# This callable is trusted application code, not user-supplied code.
def read_report(payload):
    report_id = payload["report_id"]
    return application_reports.read(report_id)

host.register_execution_handler("reports.read", read_report)
await host.start()

request = ExecutionRequest(
    requester_id="hea-runtime",
    action="reports.read",
    resource="reports:quarterly:2026",
    payload={"report_id": "quarterly-2026"},
)

# The application authenticates the person and obtains consent for this exact request.
approval = host.approve_execution_request(
    request,
    approver_id="account:authenticated-reviewer",
    human_confirmed=True,
)

result = await host.execute_approved_request(request, approval)
await host.stop()
~~~

The example illustrates the contract only. application_reports is an application-owned service and is not supplied by HEA.

## 10. Verification

26 P13 regression tests cover request validation, payload immutability, exact scope, audit requirement/failure, explicit confirmation, request binding, replay, revocation, expiry and expired-grant pruning, concurrent execution, cancellation, handler failure, async handlers and Host shutdown cleanup, including waiting for an asynchronous handler already in progress. The release report lists the actual test run and environment.

## 11. Operational recommendation

Keep the handler registry small and purpose-specific. Give each action one narrow resource scope and validate payload semantics inside the handler. Do not register general-purpose command interpreters or pass raw LLM text to a handler. Authentication and user confirmation must be implemented by the application layer before requesting an approval.


## I8 boundary

The I8 adapter transports and optionally persists RegulationRunResult and
OperationalNeedRunResult as data. It has no apply/execute/dispatch API and does
not translate a proposal into an ExecutionRequest. P13 remains a distinct
Host-owned boundary: the application must create an exact request, use a
registered trusted handler and collect explicit human confirmation before
requesting a one-shot approval.
