"""I8 HEARuntime facade tests for optional EFES integration."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from hea.core.config import HEAConfig, SecurityConfig
from hea.efes import (
    AffectiveRepresentationBuilder, AffectiveStateRefs,
    EFESIntegrationKind, EFESStateKind, EFESStatePersistence,
    EFESStatePersistenceConfig,
    RegulationRunResult,
    OperationalNeedRunResult,
)
from hea.memory import EncryptedMemoryStore, KDFParameters
from hea.runtime import HEARuntime, RuntimeErrorHEA

NOW = datetime(2026, 12, 28, 21, 0, tzinfo=timezone.utc)
FAST_KDF = KDFParameters(time_cost=1, memory_cost_kib=8192, parallelism=1)
PASSPHRASE = "synthetic-i8-runtime-integration-passphrase"


def config():
    return HEAConfig(
        security=SecurityConfig(audit_log_path="unused-audit.jsonl", audit_required=False)
    )


def make_representation():
    return AffectiveRepresentationBuilder().build(
        AffectiveStateRefs(), generated_at=NOW,
    )


class RuntimeIntegrationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = None

    def tearDown(self):
        if self.store is not None and not getattr(self.store, "_closed", False):
            self.store.close()
        self.temp.cleanup()

    def make_persistence(self):
        self.store = EncryptedMemoryStore.create(
            self.root / "memory.sqlite3", PASSPHRASE, kdf=FAST_KDF,
        )
        return EFESStatePersistence(
            self.store,
            EFESStatePersistenceConfig(
                allowed_kinds=(EFESStateKind.AFFECTIVE_REPRESENTATION,)
            ),
        )

    async def test_runtime_integration_is_opt_in_and_visible_in_features(self):
        runtime = HEARuntime(config())
        self.assertFalse(runtime.features.efes_integration)
        with self.assertRaises(RuntimeErrorHEA):
            await runtime.submit_affective_representation(make_representation())
        await runtime.start()
        with self.assertRaises(RuntimeErrorHEA):
            await runtime.submit_affective_representation(make_representation())
        await runtime.stop()

    async def test_runtime_publishes_and_exposes_latest_representation(self):
        runtime = HEARuntime(config(), efes_integration=True)
        self.assertTrue(runtime.features.efes_integration)
        self.assertFalse(runtime.features.efes_integration_persistence)
        await runtime.start()
        subscription = await runtime.host.event_bus.subscribe({"efes.representation.updated"})
        state = make_representation()
        receipt = await runtime.submit_affective_representation(state)
        event = await subscription.get()
        self.assertEqual(event.event_type, "efes.representation.updated")
        self.assertEqual(runtime.get_efes_integration_state(
            EFESIntegrationKind.AFFECTIVE_REPRESENTATION
        ), state)
        self.assertFalse(receipt.persisted)
        self.assertTrue(runtime.health()["features"]["efes_integration"])
        await subscription.close()
        await runtime.stop()

    async def test_runtime_facade_submits_regulation_and_operational_results(self):
        runtime = HEARuntime(config(), efes_integration=True)
        await runtime.start()
        reg = RegulationRunResult("policy:runtime", "1", NOW, (), ())
        needs = OperationalNeedRunResult("provider:runtime", NOW, (), ())
        reg_receipt = await runtime.submit_regulation_result(reg)
        needs_receipt = await runtime.submit_operational_needs(needs)
        self.assertEqual(reg_receipt.kind, EFESIntegrationKind.REGULATION_RESULT)
        self.assertEqual(needs_receipt.kind, EFESIntegrationKind.OPERATIONAL_NEEDS)
        self.assertEqual(
            runtime.get_efes_integration_state(EFESIntegrationKind.REGULATION_RESULT), reg
        )
        self.assertEqual(
            runtime.get_efes_integration_state(EFESIntegrationKind.OPERATIONAL_NEEDS), needs
        )
        await runtime.stop()

    async def test_runtime_uses_explicit_i5_i7_persistence_allowlist(self):
        persistence = self.make_persistence()
        runtime = HEARuntime(
            config(),
            efes_integration=True,
            efes_integration_persistence=persistence,
        )
        self.assertTrue(runtime.features.efes_integration_persistence)
        await runtime.start()
        receipt = await runtime.submit_affective_representation(make_representation())
        self.assertTrue(receipt.persisted)
        await runtime.stop()
        self.assertEqual(
            persistence.load(EFESStateKind.AFFECTIVE_REPRESENTATION),
            make_representation(),
        )

    async def test_integration_persistence_requires_explicit_enable_flag(self):
        persistence = self.make_persistence()
        with self.assertRaises(ValueError):
            HEARuntime(config(), efes_integration_persistence=persistence)

    async def test_integration_enable_flag_requires_boolean(self):
        with self.assertRaises(TypeError):
            HEARuntime(config(), efes_integration=1)


if __name__ == "__main__":
    unittest.main()
