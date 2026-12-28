import unittest

from hea.core.config import HEAConfig
from hea.core.contracts import EventContract
from hea.core.events import Event
from hea.core.host import Host, HostState
from hea.core.modules import (
    ModuleDependencyError, ModuleManifest, ModuleRegistrationError,
    ModuleShutdownError, ModuleStartupError, ModuleState,
)


class RecordingModule:
    def __init__(self, module_id, order, *, fail_start=False, fail_stop=False, emit_event=None):
        self.module_id = module_id
        self.order = order
        self.fail_start = fail_start
        self.fail_stop = fail_stop
        self.emit_event = emit_event

    async def start(self, context):
        self.order.append(f"start:{self.module_id}")
        if self.emit_event:
            await context.event_bus.publish(Event.create(self.emit_event, {"module": self.module_id}))
        if self.fail_start:
            raise RuntimeError(f"start failed: {self.module_id}")

    async def stop(self):
        self.order.append(f"stop:{self.module_id}")
        if self.fail_stop:
            raise RuntimeError(f"stop failed: {self.module_id}")


class ModuleRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_dependency_order_and_reverse_shutdown(self):
        order = []
        host = Host(HEAConfig())
        # Register dependent first: dependency resolution must still start the base first.
        host.register_module(
            ModuleManifest("ui", "1.0.0", dependencies=frozenset({"core"})),
            RecordingModule("ui", order),
        )
        host.register_module(ModuleManifest("core", "1.0.0"), RecordingModule("core", order))
        await host.start()
        self.assertEqual(order, ["start:core", "start:ui"])
        self.assertEqual(host.health()["modules"]["ui"]["state"], "RUNNING")
        await host.stop()
        self.assertEqual(order, ["start:core", "start:ui", "stop:ui", "stop:core"])

    async def test_module_event_contract_is_registered_before_host_start(self):
        order = []
        host = Host(HEAConfig())
        manifest = ModuleManifest(
            "speech", "1.0.0",
            event_contracts=(EventContract("speech.ready", required_fields={"module": str}),),
        )
        host.register_module(manifest, RecordingModule("speech", order, emit_event="speech.ready"))
        await host.start()
        self.assertEqual(order, ["start:speech"])
        await host.stop()

    async def test_missing_dependency_prevents_startup(self):
        host = Host(HEAConfig())
        host.register_module(
            ModuleManifest("ui", "1.0.0", dependencies=frozenset({"missing"})),
            RecordingModule("ui", []),
        )
        with self.assertRaises(ModuleDependencyError):
            await host.start()
        self.assertEqual(host.state, HostState.FAILED)

    async def test_dependency_cycle_prevents_startup(self):
        host = Host(HEAConfig())
        host.register_module(
            ModuleManifest("alpha", "1.0.0", dependencies=frozenset({"beta"})),
            RecordingModule("alpha", []),
        )
        host.register_module(
            ModuleManifest("beta", "1.0.0", dependencies=frozenset({"alpha"})),
            RecordingModule("beta", []),
        )
        with self.assertRaises(ModuleDependencyError):
            await host.start()
        self.assertEqual(host.state, HostState.FAILED)

    async def test_failed_start_rolls_back_already_started_modules(self):
        order = []
        host = Host(HEAConfig())
        host.register_module(ModuleManifest("base", "1.0.0"), RecordingModule("base", order))
        host.register_module(
            ModuleManifest("worker", "1.0.0", dependencies=frozenset({"base"})),
            RecordingModule("worker", order, fail_start=True),
        )
        with self.assertRaises(ModuleStartupError):
            await host.start()
        self.assertEqual(order, ["start:base", "start:worker", "stop:base"])
        self.assertEqual(host.module_manager.health()["worker"]["state"], ModuleState.FAILED.value)
        self.assertEqual(host.state, HostState.FAILED)

    async def test_shutdown_attempts_all_modules_after_one_fails(self):
        order = []
        host = Host(HEAConfig())
        host.register_module(ModuleManifest("base", "1.0.0"), RecordingModule("base", order))
        host.register_module(
            ModuleManifest("ui", "1.0.0", dependencies=frozenset({"base"})),
            RecordingModule("ui", order, fail_stop=True),
        )
        await host.start()
        with self.assertRaises(ModuleShutdownError):
            await host.stop()
        self.assertEqual(order, ["start:base", "start:ui", "stop:ui", "stop:base"])
        self.assertEqual(host.state, HostState.FAILED)

    async def test_manifest_rejects_string_dependencies(self):
        with self.assertRaises(ModuleDependencyError):
            ModuleManifest("worker", "1.0.0", dependencies="core")

    async def test_duplicate_module_id_is_rejected(self):
        host = Host(HEAConfig())
        host.register_module(ModuleManifest("core", "1.0.0"), RecordingModule("core", []))
        with self.assertRaises(ModuleRegistrationError):
            host.register_module(ModuleManifest("core", "1.0.1"), RecordingModule("core", []))

    async def test_incompatible_module_api_is_rejected(self):
        host = Host(HEAConfig())
        with self.assertRaises(ModuleRegistrationError):
            ModuleManifest("future", "1.0.0", api_version=99)

    async def test_module_cannot_be_registered_after_host_start(self):
        host = Host(HEAConfig())
        await host.start()
        with self.assertRaises(RuntimeError):
            host.register_module(ModuleManifest("late", "1.0.0"), RecordingModule("late", []))
        await host.stop()


if __name__ == "__main__":
    unittest.main()
