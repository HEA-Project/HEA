"""I8 Host, metadata-event and P10 persistence integration tests."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from hea.core.config import HEAConfig
from hea.core.events import EventBusError
from hea.core.host import Host, HostState
from hea.efes import (
    AffectiveRepresentationBuilder,
    AffectiveStateRefs,
    EFESIntegrationKind,
    EFESIntegrationError,
    EFESIntegrationPersistenceError,
    EFESIntegrationUnavailableError,
    EFESIntegrationReceipt,
    EFESStateKind,
    EFESStatePersistence,
    EFESStatePersistenceConfig,
    OperationalNeedRunResult,
    RegulationRunResult,
)
from hea.memory import EncryptedMemoryStore, KDFParameters

UTC = timezone.utc
NOW = datetime(2026, 12, 28, 20, 30, tzinfo=UTC)
FAST_KDF = KDFParameters(time_cost=1, memory_cost_kib=8192, parallelism=1)
PASSPHRASE = "synthetic-i8-integration-passphrase"


def representation():
    return AffectiveRepresentationBuilder().build(
        AffectiveStateRefs(), generated_at=NOW,
    )


def regulation_result():
    return RegulationRunResult(
        policy_id="policy:i8", policy_version="1", evaluated_at=NOW,
        proposals=(), diagnostics=(),
    )


def operational_needs():
    return OperationalNeedRunResult(
        provider_id="provider:i8", evaluated_at=NOW,
        needs=(), diagnostics=(),
    )


class EFESIntegrationFixture(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = None

    def tearDown(self):
        if self.store is not None and not getattr(self.store, "_closed", False):
            self.store.close()
        self.temp.cleanup()

    def make_persistence(self, kinds):
        self.store = EncryptedMemoryStore.create(
            self.root / "memory.sqlite3", PASSPHRASE, kdf=FAST_KDF,
        )
        return EFESStatePersistence(
            self.store,
            EFESStatePersistenceConfig(allowed_kinds=tuple(kinds)),
        )

    def register_host(self, persistence=None):
        host = Host(HEAConfig())
        host.register_efes_integration(state_persistence=persistence)
        return host


class EFESIntegrationReceiptTests(unittest.TestCase):
    def test_non_persisted_receipt_requires_no_persistence_version(self):
        receipt = EFESIntegrationReceipt(
            EFESIntegrationKind.AFFECTIVE_REPRESENTATION, "representation:i8",
            NOW, False, None, "event:i8", 1, False,
        )
        self.assertIsNone(receipt.persistence_version)

    def test_persisted_receipt_requires_positive_version(self):
        with self.assertRaises(EFESIntegrationError):
            EFESIntegrationReceipt(
                EFESIntegrationKind.REGULATION_RESULT, "regulation:i8",
                NOW, True, None, "event:i8", 0, False,
            )

    def test_duplicate_receipt_cannot_claim_event_or_write(self):
        with self.assertRaises(EFESIntegrationError):
            EFESIntegrationReceipt(
                EFESIntegrationKind.OPERATIONAL_NEEDS, "needs:i8",
                NOW, False, None, "event:i8", 0, True,
            )

    def test_receipt_rejects_naive_timestamp(self):
        with self.assertRaises(EFESIntegrationError):
            EFESIntegrationReceipt(
                EFESIntegrationKind.OPERATIONAL_NEEDS, "needs:i8",
                datetime(2026, 12, 28), False, None, "event:i8", 0, False,
            )


class EFESIntegrationHostTests(EFESIntegrationFixture):
    async def test_adapter_is_registered_as_a_lifecycle_module(self):
        host = self.register_host()
        self.assertIn("efes.integration", host.module_registry.resolve_order())
        self.assertFalse(host.health()["efes_integration"]["running"])
        await host.start()
        self.assertEqual(host.state, HostState.RUNNING)
        self.assertTrue(host.health()["efes_integration"]["running"])
        await host.stop()
        self.assertFalse(host.health()["efes_integration"]["running"])

    async def test_registration_is_pre_start_and_single_instance(self):
        host = self.register_host()
        with self.assertRaises(RuntimeError):
            host.register_efes_integration()
        await host.start()
        with self.assertRaises(RuntimeError):
            host.register_efes_integration()
        await host.stop()

    async def test_duplicate_registration_is_rejected(self):
        host = self.register_host()
        with self.assertRaises(RuntimeError):
            host.register_efes_integration()

    async def test_methods_require_explicit_integration_configuration(self):
        host = Host(HEAConfig())
        with self.assertRaises(RuntimeError):
            await host.submit_efes_representation(representation())

    async def test_submit_requires_running_host(self):
        host = self.register_host()
        with self.assertRaises(EFESIntegrationUnavailableError):
            await host.submit_efes_representation(representation())

    async def test_representation_event_is_metadata_only(self):
        host = self.register_host()
        await host.start()
        subscription = await host.event_bus.subscribe({"efes.representation.updated"})
        state = representation()
        receipt = await host.submit_efes_representation(state)
        event = await subscription.get()
        self.assertEqual(event.event_type, "efes.representation.updated")
        self.assertEqual(event.payload["representation_id"], state.representation_id)
        self.assertEqual(event.payload["component_count"], 8)
        self.assertNotIn("valence", event.payload)
        self.assertNotIn("summary", event.payload)
        self.assertEqual(receipt.subscriber_count, 1)
        self.assertIsNone(receipt.event_delivery_error)
        await subscription.close()
        await host.stop()

    async def test_regulation_event_contains_counts_not_proposal_payloads(self):
        host = self.register_host()
        await host.start()
        subscription = await host.event_bus.subscribe({"efes.regulation.proposed"})
        state = regulation_result()
        receipt = await host.submit_efes_regulation_result(state)
        event = await subscription.get()
        self.assertEqual(event.payload["proposal_count"], 0)
        self.assertEqual(event.payload["policy_id"], "policy:i8")
        self.assertNotIn("proposals", event.payload)
        self.assertEqual(receipt.kind, EFESIntegrationKind.REGULATION_RESULT)
        await subscription.close()
        await host.stop()

    async def test_operational_needs_event_contains_counts_not_metric_values(self):
        host = self.register_host()
        await host.start()
        subscription = await host.event_bus.subscribe({"efes.operational.needs_detected"})
        state = operational_needs()
        receipt = await host.submit_efes_operational_needs(state)
        event = await subscription.get()
        self.assertEqual(event.payload["need_count"], 0)
        self.assertEqual(event.payload["provider_id"], "provider:i8")
        self.assertNotIn("needs", event.payload)
        self.assertNotIn("current_value", event.payload)
        self.assertEqual(receipt.kind, EFESIntegrationKind.OPERATIONAL_NEEDS)
        await subscription.close()
        await host.stop()

    async def test_latest_snapshot_is_available_only_while_running(self):
        host = self.register_host()
        state = representation()
        await host.start()
        await host.submit_efes_representation(state)
        self.assertEqual(
            host.get_efes_integration_state(EFESIntegrationKind.AFFECTIVE_REPRESENTATION),
            state,
        )
        await host.stop()
        with self.assertRaises(EFESIntegrationUnavailableError):
            host.get_efes_integration_state(EFESIntegrationKind.AFFECTIVE_REPRESENTATION)

    async def test_duplicate_submission_is_idempotent_and_does_not_republish(self):
        host = self.register_host()
        await host.start()
        subscription = await host.event_bus.subscribe({"efes.representation.updated"})
        state = representation()
        first = await host.submit_efes_representation(state)
        published = await subscription.get()
        second = await host.submit_efes_representation(state)
        self.assertFalse(first.duplicate)
        self.assertTrue(second.duplicate)
        self.assertIsNone(second.event_id)
        self.assertEqual(second.subscriber_count, 0)
        self.assertEqual(subscription._queue.qsize(), 0)
        await subscription.close()
        await host.stop()

    async def test_event_delivery_failure_does_not_rollback_accepted_state(self):
        host = self.register_host()
        await host.start()
        state = representation()
        with mock.patch.object(host.event_bus, "publish", side_effect=EventBusError("synthetic")):
            receipt = await host.submit_efes_representation(state)
        self.assertEqual(
            host.get_efes_integration_state(EFESIntegrationKind.AFFECTIVE_REPRESENTATION),
            state,
        )
        self.assertEqual(receipt.event_delivery_error, "event_delivery_failed")
        await host.stop()

    async def test_host_does_not_expose_automatic_proposal_application(self):
        host = self.register_host()
        self.assertFalse(hasattr(host, "apply_efes_regulation_proposal"))
        self.assertFalse(hasattr(host, "execute_efes_operational_need"))

    async def test_persistence_configuration_must_include_at_least_one_i5_i7_kind(self):
        persistence = self.make_persistence((EFESStateKind.PROPOSAL_INBOX,))
        with self.assertRaises(EFESIntegrationError):
            self.register_host(persistence)


class EFESIntegrationPersistenceTests(EFESIntegrationFixture):
    async def test_all_three_i5_i7_state_families_persist_and_restore(self):
        kinds = (
            EFESStateKind.AFFECTIVE_REPRESENTATION,
            EFESStateKind.REGULATION_RESULT,
            EFESStateKind.OPERATIONAL_NEEDS,
        )
        persistence = self.make_persistence(kinds)
        first = self.register_host(persistence)
        states = {
            EFESIntegrationKind.AFFECTIVE_REPRESENTATION: representation(),
            EFESIntegrationKind.REGULATION_RESULT: regulation_result(),
            EFESIntegrationKind.OPERATIONAL_NEEDS: operational_needs(),
        }
        await first.start()
        receipts = (
            await first.submit_efes_representation(states[EFESIntegrationKind.AFFECTIVE_REPRESENTATION]),
            await first.submit_efes_regulation_result(states[EFESIntegrationKind.REGULATION_RESULT]),
            await first.submit_efes_operational_needs(states[EFESIntegrationKind.OPERATIONAL_NEEDS]),
        )
        self.assertTrue(all(x.persisted for x in receipts))
        self.assertEqual([x.persistence_version for x in receipts], [1, 1, 1])
        await first.stop()

        second = self.register_host(persistence)
        await second.start()
        for kind, expected in states.items():
            self.assertEqual(second.get_efes_integration_state(kind), expected)
        self.assertEqual(second.health()["efes_integration"]["latest_snapshots"], 3)
        await second.stop()

    async def test_partial_allowlist_persists_only_selected_kind(self):
        persistence = self.make_persistence((EFESStateKind.REGULATION_RESULT,))
        host = self.register_host(persistence)
        await host.start()
        rep = await host.submit_efes_representation(representation())
        reg = await host.submit_efes_regulation_result(regulation_result())
        needs = await host.submit_efes_operational_needs(operational_needs())
        self.assertFalse(rep.persisted)
        self.assertTrue(reg.persisted)
        self.assertFalse(needs.persisted)
        self.assertEqual(persistence.load(EFESStateKind.REGULATION_RESULT), regulation_result())
        await host.stop()

    async def test_event_failure_after_commit_keeps_encrypted_snapshot(self):
        persistence = self.make_persistence((EFESStateKind.AFFECTIVE_REPRESENTATION,))
        host = self.register_host(persistence)
        await host.start()
        state = representation()
        with mock.patch.object(host.event_bus, "publish", side_effect=EventBusError("synthetic")):
            receipt = await host.submit_efes_representation(state)
        self.assertTrue(receipt.persisted)
        self.assertEqual(receipt.event_delivery_error, "event_delivery_failed")
        self.assertEqual(
            persistence.load(EFESStateKind.AFFECTIVE_REPRESENTATION), state,
        )
        self.assertEqual(
            host.get_efes_integration_state(EFESIntegrationKind.AFFECTIVE_REPRESENTATION),
            state,
        )
        await host.stop()

    async def test_persistence_failure_prevents_latest_state_and_event(self):
        persistence = self.make_persistence((EFESStateKind.AFFECTIVE_REPRESENTATION,))
        host = self.register_host(persistence)
        await host.start()
        subscription = await host.event_bus.subscribe({"efes.representation.updated"})
        with mock.patch.object(persistence, "save", side_effect=RuntimeError("disk failure")):
            with self.assertRaises(EFESIntegrationPersistenceError):
                await host.submit_efes_representation(representation())
        self.assertIsNone(host.get_efes_integration_state(EFESIntegrationKind.AFFECTIVE_REPRESENTATION))
        self.assertEqual(subscription._queue.qsize(), 0)
        await subscription.close()
        await host.stop()

    async def test_persistence_is_disabled_when_not_configured(self):
        host = self.register_host()
        await host.start()
        receipt = await host.submit_efes_representation(representation())
        self.assertFalse(receipt.persisted)
        self.assertIsNone(receipt.persistence_version)
        await host.stop()

    async def test_restored_state_is_not_republished_automatically(self):
        persistence = self.make_persistence((EFESStateKind.REGULATION_RESULT,))
        first = self.register_host(persistence)
        state = regulation_result()
        await first.start()
        await first.submit_efes_regulation_result(state)
        await first.stop()

        second = self.register_host(persistence)
        await second.start()
        subscription = await second.event_bus.subscribe({"efes.regulation.proposed"})
        self.assertEqual(
            second.get_efes_integration_state(EFESIntegrationKind.REGULATION_RESULT),
            state,
        )
        self.assertEqual(subscription._queue.qsize(), 0)
        await subscription.close()
        await second.stop()

    async def test_duplicate_persisted_submission_does_not_create_version(self):
        persistence = self.make_persistence((EFESStateKind.AFFECTIVE_REPRESENTATION,))
        host = self.register_host(persistence)
        await host.start()
        state = representation()
        first = await host.submit_efes_representation(state)
        second = await host.submit_efes_representation(state)
        self.assertEqual(first.persistence_version, 1)
        self.assertTrue(second.duplicate)
        self.assertFalse(second.persisted)
        await host.stop()
        self.assertEqual(persistence.load(EFESStateKind.AFFECTIVE_REPRESENTATION), state)

    async def test_p10_incompatible_or_corrupt_state_prevents_module_start(self):
        persistence = self.make_persistence((EFESStateKind.REGULATION_RESULT,))
        persistence.save(EFESStateKind.REGULATION_RESULT, regulation_result())
        record = self.store.list_records(limit=5)[0]
        self.store.update(record.record_id, "not-a-valid-envelope")
        broken = self.register_host(persistence)
        from hea.core.modules import ModuleStartupError
        with self.assertRaises(ModuleStartupError):
            await broken.start()


if __name__ == "__main__":
    unittest.main()
