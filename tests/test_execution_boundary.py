"""P13 regression tests for Host-owned execution authorization."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from hea.core.config import HEAConfig
from hea.core.host import Host, HostState
from hea.runtime import HEARuntime
from hea.security import (
    ExecutionApprovalCredential,
    ExecutionAuditError,
    ExecutionBoundary,
    ExecutionBoundaryError,
    ExecutionDeniedError,
    ExecutionHandlerError,
    ExecutionRequest,
    HashChainAuditLog,
    PermissionGate,
)


UTC = timezone.utc


def make_request(
    *,
    request_id: str = "request:test",
    action: str = "demo.read",
    resource: str = "workspace:report:42",
    payload=None,
    created_at: datetime | None = None,
    ttl_seconds: float = 120.0,
) -> ExecutionRequest:
    return ExecutionRequest(
        requester_id="agent:unit-test",
        request_id=request_id,
        action=action,
        resource=resource,
        payload={"value": "safe"} if payload is None else payload,
        created_at=created_at or datetime.now(UTC),
        ttl_seconds=ttl_seconds,
    )


class ExecutionRequestContractTests(unittest.TestCase):
    def test_payload_is_deeply_frozen_and_digest_is_stable(self):
        source = {"nested": {"items": [1, 2]}, "value": "original"}
        request = make_request(payload=source)
        original_digest = request.payload_sha256
        source["nested"]["items"].append(3)
        source["value"] = "changed"
        self.assertEqual(tuple(request.payload["nested"]["items"]), (1, 2))
        self.assertEqual(request.payload["value"], "original")
        self.assertEqual(request.payload_sha256, original_digest)
        with self.assertRaises(TypeError):
            request.payload["value"] = "overwrite"
        with self.assertRaises(TypeError):
            request.payload["nested"]["other"] = True

    def test_payload_rejects_non_json_nan_and_oversized_values(self):
        with self.assertRaises(ExecutionBoundaryError):
            make_request(payload={"bad": object()})
        with self.assertRaises(ExecutionBoundaryError):
            make_request(payload={"bad": float("nan")})
        with self.assertRaises(ExecutionBoundaryError):
            make_request(payload={"outer": {7: "non-string key"}})
        with self.assertRaises(ExecutionBoundaryError):
            make_request(payload={"large": "x" * 20_000})

    def test_resource_and_action_scopes_must_be_exact(self):
        with self.assertRaises(ExecutionBoundaryError):
            make_request(resource="workspace:*")
        with self.assertRaises(ExecutionBoundaryError):
            make_request(action="demo.*")
        with self.assertRaises(ExecutionBoundaryError):
            make_request(resource="workspace:\nunsafe")

    def test_request_requires_aware_time_and_bounded_ttl(self):
        with self.assertRaises(ExecutionBoundaryError):
            make_request(created_at=datetime.now())
        with self.assertRaises(ExecutionBoundaryError):
            make_request(ttl_seconds=float("inf"))
        with self.assertRaises(ExecutionBoundaryError):
            make_request(ttl_seconds=0.5)


class ExecutionBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.audit_path = Path(self.temp.name) / "execution.jsonl"
        self.audit = HashChainAuditLog(self.audit_path)
        self.gate = PermissionGate(self.audit)
        self.boundary = ExecutionBoundary(self.gate, audit_log=self.audit)
        self.calls = []
        self.boundary.register_handler(
            "demo.read",
            lambda payload: self.calls.append(dict(payload)) or "completed",
        )
        self.boundary.seal()

    async def asyncTearDown(self):
        self.temp.cleanup()

    def approve(self, request=None, **kwargs):
        return self.boundary.approve(
            request or make_request(),
            approver_id=kwargs.get("approver_id", "user:reviewer"),
            human_confirmed=kwargs.get("human_confirmed", True),
            ttl_seconds=kwargs.get("ttl_seconds", 60.0),
        )

    async def test_success_is_one_shot_and_metadata_only_audited(self):
        secret = "DO_NOT_WRITE_THIS_PAYLOAD_TO_AUDIT"
        request = make_request(payload={"value": "safe", "secret": secret})
        credential = self.approve(request)
        self.assertNotIn(credential.token, repr(credential))
        result = await self.boundary.execute(request, credential)
        self.assertEqual(result, "completed")
        self.assertEqual(len(self.calls), 1)
        with self.assertRaises(ExecutionDeniedError):
            await self.boundary.execute(request, credential)

        valid, _ = self.audit.verify()
        self.assertTrue(valid)
        raw = self.audit_path.read_text(encoding="utf-8")
        self.assertNotIn(secret, raw)
        self.assertNotIn(credential.token, raw)
        records = [json.loads(line) for line in raw.splitlines()]
        actions = [item["action"] for item in records]
        self.assertIn("capability.grant", actions)
        self.assertIn("execution.approval", actions)
        self.assertIn("execution.dispatch", actions)
        self.assertIn("execution.completed", actions)
        self.assertIn("capability.revoke", actions)

    async def test_approval_requires_human_confirmation_and_audit(self):
        request = make_request()
        with self.assertRaises(ExecutionDeniedError):
            self.approve(request, human_confirmed=False)

        no_audit = ExecutionBoundary(PermissionGate(), audit_log=None)
        no_audit.register_handler("demo.read", lambda payload: None)
        no_audit.seal()
        with self.assertRaises(ExecutionAuditError):
            no_audit.approve(
                request,
                approver_id="user:reviewer",
                human_confirmed=True,
            )

    async def test_approval_audit_failure_revokes_capability_and_creates_no_token(self):
        original_append = self.audit.append

        def fail_approval_record(**kwargs):
            if kwargs.get("action") == "execution.approval":
                raise OSError("synthetic audit outage")
            return original_append(**kwargs)

        self.audit.append = fail_approval_record
        with self.assertRaises(ExecutionAuditError):
            self.approve(make_request(request_id="request:audit-approval"))
        self.assertEqual(self.boundary.health()["pending_approvals"], 0)
        self.assertEqual(self.gate.active_capabilities(), ())

    async def test_dispatch_audit_failure_prevents_handler_invocation(self):
        request = make_request(request_id="request:audit-dispatch")
        credential = self.approve(request)
        original_append = self.audit.append

        def fail_dispatch_record(**kwargs):
            if kwargs.get("action") == "execution.dispatch":
                raise OSError("synthetic audit outage")
            return original_append(**kwargs)

        self.audit.append = fail_dispatch_record
        with self.assertRaises(ExecutionAuditError):
            await self.boundary.execute(request, credential)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.boundary.health()["pending_approvals"], 0)
        self.assertEqual(self.gate.active_capabilities(), ())

    async def test_completion_audit_failure_never_replays_handler(self):
        request = make_request(request_id="request:audit-completion")
        credential = self.approve(request)
        original_append = self.audit.append

        def fail_completion_record(**kwargs):
            if kwargs.get("action") == "execution.completed":
                raise OSError("synthetic audit outage")
            return original_append(**kwargs)

        self.audit.append = fail_completion_record
        with self.assertRaises(ExecutionAuditError):
            await self.boundary.execute(request, credential)
        self.assertEqual(len(self.calls), 1)
        with self.assertRaises(ExecutionDeniedError):
            await self.boundary.execute(request, credential)
        self.assertEqual(len(self.calls), 1)

    async def test_unknown_action_and_unsealed_boundary_are_denied(self):
        request = make_request(action="demo.unknown")
        with self.assertRaises(ExecutionDeniedError):
            self.approve(request)

        unsealed = ExecutionBoundary(self.gate, audit_log=self.audit)
        unsealed.register_handler("demo.read", lambda payload: None)
        with self.assertRaises(ExecutionDeniedError):
            unsealed.approve(
                make_request(),
                approver_id="user:reviewer",
                human_confirmed=True,
            )

    async def test_approval_is_bound_to_exact_payload_action_and_resource(self):
        request = make_request(payload={"value": "approved"})
        credential = self.approve(request)
        altered_payload = make_request(
            request_id=request.request_id,
            payload={"value": "changed"},
        )
        altered_action = make_request(
            request_id=request.request_id,
            action="demo.other",
            payload={"value": "approved"},
        )
        altered_resource = make_request(
            request_id=request.request_id,
            resource="workspace:report:other",
            payload={"value": "approved"},
        )
        for altered in (altered_payload, altered_action, altered_resource):
            with self.assertRaises(ExecutionDeniedError):
                await self.boundary.execute(altered, credential)
        self.assertEqual(self.calls, [])
        self.assertEqual(
            await self.boundary.execute(request, credential),
            "completed",
        )

    async def test_revoked_approval_cannot_execute(self):
        request = make_request()
        credential = self.approve(request)
        self.assertTrue(self.boundary.revoke(credential))
        self.assertFalse(self.boundary.revoke(credential))
        with self.assertRaises(ExecutionDeniedError):
            await self.boundary.execute(request, credential)
        self.assertEqual(self.calls, [])

    async def test_expired_pending_approvals_are_pruned_before_capacity_check(self):
        for index in range(128):
            request = make_request(request_id=f"request:pending-{index}")
            self.approve(request, ttl_seconds=1)
        self.assertEqual(self.boundary.health()["pending_approvals"], 128)
        await asyncio.sleep(1.05)
        request = make_request(request_id="request:after-prune")
        self.approve(request, ttl_seconds=30)
        self.assertEqual(self.boundary.health()["pending_approvals"], 1)
        self.assertEqual(len(self.gate.active_capabilities()), 1)

    async def test_expired_request_cannot_be_approved(self):
        request = make_request(
            created_at=datetime.now(UTC) - timedelta(seconds=5),
            ttl_seconds=1,
        )
        with self.assertRaises(ExecutionDeniedError):
            self.approve(request)

    async def test_expired_approval_is_revoked_and_denied(self):
        request = make_request(ttl_seconds=120)
        credential = self.approve(request, ttl_seconds=1)
        await asyncio.sleep(1.05)
        with self.assertRaises(ExecutionDeniedError):
            await self.boundary.execute(request, credential)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.boundary.health()["pending_approvals"], 0)

    async def test_concurrent_replay_dispatches_at_most_once(self):
        request = make_request()
        credential = self.approve(request)
        outcomes = await asyncio.gather(
            self.boundary.execute(request, credential),
            self.boundary.execute(request, credential),
            self.boundary.execute(request, credential),
            return_exceptions=True,
        )
        successes = [item for item in outcomes if item == "completed"]
        failures = [item for item in outcomes if isinstance(item, Exception)]
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(failures), 2)
        self.assertTrue(all(isinstance(item, ExecutionDeniedError) for item in failures))
        self.assertEqual(len(self.calls), 1)

    async def test_async_registered_handler_is_supported(self):
        async def async_handler(payload):
            await asyncio.sleep(0)
            return payload["value"]

        boundary = ExecutionBoundary(self.gate, audit_log=self.audit)
        boundary.register_handler("demo.read", async_handler)
        boundary.seal()
        request = make_request()
        credential = boundary.approve(
            request,
            approver_id="user:reviewer-async",
            human_confirmed=True,
        )
        self.assertEqual(await boundary.execute(request, credential), "safe")

    async def test_handler_failure_consumes_approval_without_replay(self):
        boundary = ExecutionBoundary(self.gate, audit_log=self.audit)
        def failed_handler(payload):
            raise ValueError("synthetic failure")

        boundary.register_handler("demo.read", failed_handler)
        boundary.seal()
        request = make_request()
        credential = boundary.approve(
            request,
            approver_id="user:reviewer-failure",
            human_confirmed=True,
        )
        with self.assertRaises(ExecutionHandlerError):
            await boundary.execute(request, credential)
        with self.assertRaises(ExecutionDeniedError):
            await boundary.execute(request, credential)
        raw = self.audit_path.read_text(encoding="utf-8")
        self.assertIn("execution.failed", raw)

    async def test_registry_is_immutable_after_seal(self):
        with self.assertRaises(ExecutionBoundaryError):
            self.boundary.register_handler("demo.other", lambda payload: None)

    async def test_shutdown_revokes_pending_host_approvals(self):
        host = Host(HEAConfig(), audit_log=self.audit)
        host.register_execution_handler("demo.read", lambda payload: "done")
        await host.start()
        request = make_request()
        credential = host.approve_execution_request(
            request,
            approver_id="user:host",
            human_confirmed=True,
        )
        self.assertEqual(host.health()["execution_boundary"]["pending_approvals"], 1)
        await host.stop()
        self.assertEqual(host.state, HostState.STOPPED)
        self.assertTrue(host.health()["execution_boundary"]["closed"])
        self.assertEqual(host.health()["execution_boundary"]["pending_approvals"], 0)
        self.assertEqual(host.permission_gate.active_capabilities(), ())
        with self.assertRaises(RuntimeError):
            await host.execute_approved_request(request, credential)

    async def test_host_seals_registry_and_dispatches_registered_code(self):
        host = Host(HEAConfig(), audit_log=self.audit)
        result = []
        host.register_execution_handler(
            "demo.read",
            lambda payload: result.append(payload["value"]) or "ok",
        )
        await host.start()
        with self.assertRaises(RuntimeError):
            host.register_execution_handler("demo.late", lambda payload: None)
        request = make_request()
        credential = host.approve_execution_request(
            request,
            approver_id="user:host",
            human_confirmed=True,
        )
        self.assertEqual(
            await host.execute_approved_request(request, credential),
            "ok",
        )
        self.assertEqual(result, ["safe"])
        await host.stop()

    async def test_cancelled_handler_is_audited_and_approval_stays_consumed(self):
        boundary = ExecutionBoundary(self.gate, audit_log=self.audit)
        handler_started = asyncio.Event()

        async def cancellable_handler(payload):
            handler_started.set()
            await asyncio.Event().wait()

        boundary.register_handler("demo.read", cancellable_handler)
        boundary.seal()
        request = make_request(request_id="request:cancelled")
        credential = boundary.approve(
            request,
            approver_id="user:cancelled",
            human_confirmed=True,
        )
        task = asyncio.create_task(boundary.execute(request, credential))
        await handler_started.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        with self.assertRaises(ExecutionDeniedError):
            await boundary.execute(request, credential)
        self.assertIn("execution.cancelled", self.audit_path.read_text(encoding="utf-8"))

    async def test_host_shutdown_waits_for_inflight_handler(self):
        host = Host(HEAConfig(), audit_log=self.audit)
        handler_started = asyncio.Event()
        release_handler = asyncio.Event()

        async def slow_handler(payload):
            handler_started.set()
            await release_handler.wait()
            return payload["value"]

        host.register_execution_handler("demo.read", slow_handler)
        await host.start()
        request = make_request(request_id="request:shutdown-wait")
        credential = host.approve_execution_request(
            request,
            approver_id="user:shutdown-wait",
            human_confirmed=True,
        )
        dispatch_task = asyncio.create_task(
            host.execute_approved_request(request, credential)
        )
        await handler_started.wait()
        shutdown_task = asyncio.create_task(host.stop())
        await asyncio.sleep(0.02)
        self.assertFalse(shutdown_task.done())
        release_handler.set()
        self.assertEqual(await dispatch_task, "safe")
        await shutdown_task
        self.assertEqual(host.state, HostState.STOPPED)
        self.assertTrue(host.health()["execution_boundary"]["closed"])

    async def test_runtime_facade_routes_approved_action_through_host(self):
        runtime = HEARuntime(HEAConfig(), audit_log=self.audit)
        seen = []
        runtime.register_execution_handler(
            "demo.read",
            lambda payload: seen.append(payload["value"]) or "runtime-ok",
        )
        with self.assertRaises(RuntimeError):
            runtime.approve_execution_request(
                make_request(),
                approver_id="user:runtime",
                human_confirmed=True,
            )
        await runtime.start()
        request = make_request(request_id="request:runtime")
        credential = runtime.approve_execution_request(
            request,
            approver_id="user:runtime",
            human_confirmed=True,
        )
        result = await runtime.execute_approved_request(request, credential)
        self.assertEqual(result, "runtime-ok")
        self.assertEqual(seen, ["safe"])
        await runtime.stop()

    async def test_runtime_stop_before_start_closes_unstarted_boundary(self):
        runtime = HEARuntime(HEAConfig(), audit_log=self.audit)
        runtime.register_execution_handler("demo.read", lambda payload: None)
        await runtime.stop()
        self.assertTrue(runtime.health()["execution_boundary"]["closed"])
        with self.assertRaises(ExecutionBoundaryError):
            runtime.host.register_execution_handler("demo.late", lambda payload: None)

    async def test_acknowledgement_state_does_not_create_an_execution_grant(self):
        # Review inbox metadata and the action dispatcher have separate contracts.
        self.assertFalse(hasattr(self.boundary, "approve_reviewed_proposal"))
        self.assertEqual(self.boundary.health()["pending_approvals"], 0)


if __name__ == "__main__":
    unittest.main()
