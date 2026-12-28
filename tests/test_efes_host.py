"""P8 tests for the Host-managed EFES proposal inbox integration."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from hea.security.audit import HashChainAuditLog

from hea.core.config import HEAConfig, SecurityConfig
from hea.core.host import Host, HostState
from hea.efes import (
    AffectiveEvent,
    AppraisalCondition,
    ArbitrationPolicy,
    ConditionOperator,
    EventProvenance,
    MotivationalEngine,
    ProposalInbox,
    ProposalInboxConfig,
    ProposalInboxError,
    ProposalReviewStatus,
    TendencyArbitrator,
    TendencyKind,
    TendencyRule,
    build_payload_appraisal_engine,
    create_emotion_episode,
)
from hea.efes.host import (
    ProposalHostIntegrationError,
    ProposalReviewerAuthorizationError,
    ProposalReviewerCredential,
)
from hea.runtime import HEARuntime


UTC = timezone.utc


def make_result(
    *,
    ttl: float = 120.0,
    policy_id: str = "policy:host",
    base: datetime | None = None,
):
    timestamp = base or (datetime.now(UTC) - timedelta(seconds=3))
    event = AffectiveEvent(
        event_id="event:host",
        event_type="appraisal.observation",
        source="fixture.host",
        occurred_at=timestamp,
        received_at=timestamp,
        payload={"appraisal": {"novelty": 0.9}},
        provenance=EventProvenance(
            "fixture.host", "synthetic", ("fixture:host-source",)
        ),
    )
    appraisal = build_payload_appraisal_engine().evaluate(
        event, evaluated_at=timestamp
    )
    episode = create_emotion_episode(appraisal, episode_id="episode:host")
    rule = TendencyRule(
        rule_id="rule:host",
        version="1",
        kind=TendencyKind.REVIEW,
        conditions=(
            AppraisalCondition(
                "novelty", ConditionOperator.GREATER_THAN_OR_EQUAL, 0.5
            ),
        ),
        priority=0.6,
        urgency=0.4,
        ttl_seconds=ttl,
    )
    run = MotivationalEngine((rule,)).evaluate(
        appraisal.profile, episode, evaluated_at=timestamp + timedelta(seconds=1)
    )
    return TendencyArbitrator(
        ArbitrationPolicy(policy_id, "1", ())
    ).arbitrate(run, evaluated_at=timestamp + timedelta(seconds=2))


def make_inbox():
    return ProposalInbox(
        ProposalInboxConfig("inbox:host", "1", ("policy:host",), max_pending=8)
    )


class ProposalHostIntegrationTests(unittest.IsolatedAsyncioTestCase):
    def make_host(self, clock=None):
        host = Host(HEAConfig())
        host.register_proposal_inbox(make_inbox(), clock=clock)
        return host

    async def test_inbox_is_a_host_lifecycle_module(self):
        host = self.make_host()
        self.assertIn("efes.proposal_inbox", host.module_registry.resolve_order())
        self.assertFalse(host.health()["efes_proposal_inbox"]["running"])
        await host.start()
        self.assertEqual(host.state, HostState.RUNNING)
        self.assertTrue(host.health()["efes_proposal_inbox"]["running"])
        self.assertTrue(host.health()["healthy"])
        await host.stop()
        self.assertFalse(host.health()["efes_proposal_inbox"]["running"])

    async def test_registration_is_pre_start_and_single_instance_only(self):
        host = self.make_host()
        with self.assertRaises(RuntimeError):
            host.register_proposal_inbox(make_inbox())
        await host.start()
        with self.assertRaises(RuntimeError):
            host.register_proposal_inbox(make_inbox())
        await host.stop()

    async def test_submission_and_review_require_running_host(self):
        host = self.make_host()
        result = make_result()
        with self.assertRaises(ProposalHostIntegrationError):
            await host.submit_efes_proposals(result)
        await host.start()
        receipt = await host.submit_efes_proposals(result)
        self.assertEqual(len(receipt.added_entry_ids), 1)
        pending = host.list_efes_proposals(status=ProposalReviewStatus.PENDING)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].tendency_id, result.selected[0].tendency_id)
        await host.stop()

    async def test_review_requires_unforgeable_bearer_credential(self):
        host = self.make_host()
        credential = host.grant_efes_proposal_reviewer("reviewer:one")
        result = make_result()
        await host.start()
        await host.submit_efes_proposals(result)
        fake = ProposalReviewerCredential(
            inbox_id="inbox:host",
            reviewer_id="reviewer:one",
            expires_at=credential.expires_at,
            token="x" * 48,
        )
        with self.assertRaises(ProposalReviewerAuthorizationError):
            await host.review_efes_proposal(
                result.selected[0].tendency_id,
                credential=fake,
                status=ProposalReviewStatus.ACKNOWLEDGED,
            )
        await host.stop()

    async def test_valid_credential_authorizes_review_but_not_execution(self):
        host = self.make_host()
        credential = host.grant_efes_proposal_reviewer("reviewer:one")
        self.assertNotIn(credential.token, repr(credential))
        result = make_result()
        await host.start()
        await host.submit_efes_proposals(result)
        entry = await host.review_efes_proposal(
            result.selected[0].tendency_id,
            credential=credential,
            status=ProposalReviewStatus.ACKNOWLEDGED,
        )
        self.assertEqual(entry.status, ProposalReviewStatus.ACKNOWLEDGED)
        self.assertEqual(entry.reviewer_id, "reviewer:one")
        self.assertFalse(hasattr(entry, "execute"))
        await host.stop()

    async def test_revoked_credential_is_denied(self):
        host = self.make_host()
        credential = host.grant_efes_proposal_reviewer("reviewer:revoked")
        result = make_result()
        await host.start()
        await host.submit_efes_proposals(result)
        self.assertTrue(host.revoke_efes_proposal_reviewer(credential))
        with self.assertRaises(ProposalReviewerAuthorizationError):
            await host.review_efes_proposal(
                result.selected[0].tendency_id,
                credential=credential,
                status=ProposalReviewStatus.DISMISSED,
            )
        await host.stop()

    async def test_reviewer_credentials_are_bounded_and_have_bounded_ttl(self):
        host = self.make_host()
        with self.assertRaises(ProposalHostIntegrationError):
            host.grant_efes_proposal_reviewer("reviewer:bad", ttl_seconds=0)
        with self.assertRaises(ProposalHostIntegrationError):
            host.grant_efes_proposal_reviewer("reviewer:bad", ttl_seconds=86_401)
        credential = host.grant_efes_proposal_reviewer(
            "reviewer:one", ttl_seconds=30
        )
        with self.assertRaises(ProposalHostIntegrationError):
            host.grant_efes_proposal_reviewer("reviewer:one")
        self.assertTrue(host.revoke_efes_proposal_reviewer(credential))

    async def test_expired_reviewer_credential_is_denied(self):
        now = [datetime.now(UTC)]
        host = self.make_host(clock=lambda: now[0])
        credential = host.grant_efes_proposal_reviewer(
            "reviewer:expired", ttl_seconds=1
        )
        now[0] += timedelta(seconds=2)
        result = make_result(base=now[0] - timedelta(seconds=3))
        await host.start()
        await host.submit_efes_proposals(result)
        with self.assertRaises(ProposalReviewerAuthorizationError):
            await host.review_efes_proposal(
                result.selected[0].tendency_id,
                credential=credential,
                status=ProposalReviewStatus.ACKNOWLEDGED,
            )
        await host.stop()

    async def test_injected_host_clock_is_used_by_permission_expiry_checks(self):
        now = [datetime.now(UTC) - timedelta(days=1)]
        host = self.make_host(clock=lambda: now[0])
        credential = host.grant_efes_proposal_reviewer("reviewer:clock", ttl_seconds=60)
        result = make_result(base=now[0] - timedelta(seconds=3))
        await host.start()
        await host.submit_efes_proposals(result)
        entry = await host.review_efes_proposal(
            result.selected[0].tendency_id,
            credential=credential,
            status=ProposalReviewStatus.ACKNOWLEDGED,
        )
        self.assertEqual(entry.status, ProposalReviewStatus.ACKNOWLEDGED)
        await host.stop()

    async def test_review_event_contains_metadata_not_token_or_proposal_payload(self):
        host = self.make_host()
        credential = host.grant_efes_proposal_reviewer("reviewer:event")
        result = make_result()
        await host.start()
        subscription = await host.event_bus.subscribe(
            {"efes.proposal.submitted", "efes.proposal.reviewed"}
        )
        await host.submit_efes_proposals(result)
        submitted = await subscription.get()
        self.assertEqual(
            set(submitted.payload),
            {
                "inbox_id", "policy_id", "policy_version", "added_count",
                "duplicate_count", "expired_count",
            },
        )
        await host.review_efes_proposal(
            result.selected[0].tendency_id,
            credential=credential,
            status=ProposalReviewStatus.DEFERRED,
        )
        reviewed = await subscription.get()
        self.assertEqual(reviewed.payload["reviewer_id"], "reviewer:event")
        self.assertNotIn("token", reviewed.payload)
        self.assertNotIn("payload", reviewed.payload)
        self.assertNotIn(credential.token, repr(dict(reviewed.payload)))
        await subscription.close()
        await host.stop()

    async def test_expiry_is_host_clock_driven_and_emits_count_only(self):
        now = [datetime.now(UTC)]
        host = self.make_host(clock=lambda: now[0])
        result = make_result(ttl=5, base=now[0] - timedelta(seconds=3))
        await host.start()
        subscription = await host.event_bus.subscribe({"efes.proposal.expired"})
        await host.submit_efes_proposals(result)
        now[0] = result.selected[0].expires_at + timedelta(seconds=1)
        expired = await host.refresh_efes_proposals()
        self.assertEqual(len(expired), 1)
        event = await subscription.get()
        self.assertEqual(event.payload["expired_count"], 1)
        self.assertEqual(
            set(event.payload), {"inbox_id", "expired_count", "refreshed_at"}
        )
        await subscription.close()
        await host.stop()

    async def test_expired_proposal_cannot_be_acknowledged(self):
        now = [datetime.now(UTC)]
        host = self.make_host(clock=lambda: now[0])
        result = make_result(ttl=5, base=now[0] - timedelta(seconds=3))
        await host.start()
        await host.submit_efes_proposals(result)
        now[0] = result.selected[0].expires_at
        entry = await host.review_efes_proposal(
            result.selected[0].tendency_id,
            credential=host.grant_efes_proposal_reviewer("reviewer:late"),
            status=ProposalReviewStatus.ACKNOWLEDGED,
        )
        self.assertEqual(entry.status, ProposalReviewStatus.EXPIRED)
        self.assertIsNone(entry.reviewer_id)
        await host.stop()

    async def test_shutdown_revokes_credentials_and_disables_adapter(self):
        host = self.make_host()
        credential = host.grant_efes_proposal_reviewer("reviewer:shutdown")
        await host.start()
        await host.stop()
        with self.assertRaises(ProposalHostIntegrationError):
            await host.refresh_efes_proposals()
        with self.assertRaises(ProposalReviewerAuthorizationError):
            host.revoke_efes_proposal_reviewer(credential)

    async def test_proposal_adapter_has_no_acp_or_execution_surface(self):
        host = self.make_host()
        adapter = host.module_registry.get("efes.proposal_inbox").implementation
        self.assertFalse(hasattr(adapter, "run_acp_cycle"))
        self.assertFalse(hasattr(adapter, "execute"))
        self.assertFalse(hasattr(adapter, "approve_action"))

    async def test_runtime_facade_registers_and_exposes_proposal_inbox(self):
        runtime = HEARuntime(
            HEAConfig(
                security=SecurityConfig(
                    audit_log_path="unused-audit.jsonl",
                    audit_required=False,
                )
            ),
            proposal_inbox=make_inbox(),
        )
        credential = runtime.grant_proposal_reviewer("reviewer:runtime")
        self.assertTrue(runtime.features.proposal_inbox)
        await runtime.start()
        self.assertTrue(runtime.health()["features"]["proposal_inbox"])
        result = make_result()
        receipt = await runtime.submit_proposals(result)
        self.assertEqual(len(receipt.added_entry_ids), 1)
        pending = runtime.list_proposals(status=ProposalReviewStatus.PENDING)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].tendency_id, result.selected[0].tendency_id)
        reviewed = await runtime.review_proposal(
            result.selected[0].tendency_id,
            credential=credential,
            status=ProposalReviewStatus.ACKNOWLEDGED,
        )
        self.assertEqual(reviewed.reviewer_id, "reviewer:runtime")
        await runtime.stop()


    async def test_permission_decisions_are_hash_chain_audited_when_configured(self):
        with tempfile.TemporaryDirectory() as directory:
            audit = HashChainAuditLog(Path(directory) / "permissions.jsonl")
            host = Host(HEAConfig(), audit_log=audit)
            host.register_proposal_inbox(make_inbox())
            credential = host.grant_efes_proposal_reviewer("reviewer:audit")
            result = make_result()
            await host.start()
            await host.submit_efes_proposals(result)
            await host.review_efes_proposal(
                result.selected[0].tendency_id,
                credential=credential,
                status=ProposalReviewStatus.ACKNOWLEDGED,
            )
            await host.stop()

            valid, _ = audit.verify()
            self.assertTrue(valid)
            records = [
                json.loads(line)
                for line in (Path(directory) / "permissions.jsonl").read_text(
                    encoding="utf-8"
                ).splitlines()
            ]
            actions = [record["action"] for record in records]
            self.assertIn("capability.grant", actions)
            self.assertIn("efes.proposal.review", actions)
            self.assertIn("capability.revoke", actions)
            self.assertNotIn(credential.token, repr(records))


    async def test_concurrent_submissions_are_serialized_and_idempotent(self):
        host = self.make_host()
        result = make_result()
        await host.start()
        receipts = await asyncio.gather(
            *(host.submit_efes_proposals(result) for _ in range(32))
        )
        self.assertEqual(
            sum(len(item.added_entry_ids) for item in receipts),
            1,
        )
        self.assertEqual(
            sum(len(item.duplicate_tendency_ids) for item in receipts),
            31,
        )
        self.assertEqual(len(host.list_efes_proposals()), 1)
        await host.stop()

    async def test_concurrent_reviews_allow_only_one_terminal_transition(self):
        host = self.make_host()
        credential = host.grant_efes_proposal_reviewer("reviewer:concurrent")
        result = make_result()
        await host.start()
        await host.submit_efes_proposals(result)
        tendency_id = result.selected[0].tendency_id
        statuses = (
            ProposalReviewStatus.ACKNOWLEDGED,
            ProposalReviewStatus.DISMISSED,
            ProposalReviewStatus.DEFERRED,
        ) * 8
        outcomes = await asyncio.gather(
            *(
                host.review_efes_proposal(
                    tendency_id,
                    credential=credential,
                    status=status,
                )
                for status in statuses
            ),
            return_exceptions=True,
        )
        successes = tuple(item for item in outcomes if not isinstance(item, Exception))
        failures = tuple(item for item in outcomes if isinstance(item, Exception))
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(failures), len(statuses) - 1)
        self.assertTrue(all(isinstance(item, ProposalInboxError) for item in failures))
        self.assertEqual(
            host.list_efes_proposals()[0].status,
            successes[0].status,
        )
        await host.stop()

    async def test_concurrent_reviewer_grants_respect_capacity(self):
        host = self.make_host()
        workers = 96

        def grant(index):
            try:
                return host.grant_efes_proposal_reviewer(
                    f"reviewer:p11-{index}"
                )
            except ProposalHostIntegrationError:
                return None

        with ThreadPoolExecutor(max_workers=workers) as pool:
            credentials = tuple(pool.map(grant, range(workers)))

        accepted = tuple(item for item in credentials if item is not None)
        rejected = tuple(item for item in credentials if item is None)
        self.assertEqual(len(accepted), 64)
        self.assertEqual(len(rejected), workers - 64)
        self.assertEqual(
            host.health()["efes_proposal_inbox"]["reviewer_credentials"],
            64,
        )
        self.assertEqual(len(host.permission_gate.active_capabilities()), 64)


if __name__ == "__main__":
    unittest.main()
