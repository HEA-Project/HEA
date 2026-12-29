from __future__ import annotations

import logging
import unittest

from hea.core.host import HostState
from hea.core.modules import ModuleContext, ModuleManager, ModuleRegistry
from hea.core.events import EventBus
from hea.desktop.integration import register_desktop_modules
from hea.desktop.lm import LorkspaceModule, WorkspaceArea, WorkspaceConfig, WorkspaceRect
from hea.desktop.lrmm import CursorConfig, LRMM


class FakeHost:
    def __init__(self):
        self.state = HostState.STOPPED
        self.registry = ModuleRegistry()
        self.context = ModuleContext("test", EventBus(), logging.getLogger("test"))

    def register_module(self, manifest, implementation):
        self.registry.register(manifest, implementation)


class FakeCaptureBackend:
    def capture(self, rect):
        return b""


class FakeCursorBackend:
    def get_position(self):
        return 1, 1

    def move_to(self, x, y):
        pass


class DesktopIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_registration_orders_lrmm_after_lm(self):
        lm = LorkspaceModule(
            WorkspaceConfig(
                "workspace", (WorkspaceArea("main", WorkspaceRect(0, 0, 20, 20)),)
            ),
            FakeCaptureBackend(),
        )
        lrmm = LRMM(lm, FakeCursorBackend(), CursorConfig())
        host = FakeHost()
        register_desktop_modules(host, lm, lrmm)
        self.assertEqual(
            host.registry.resolve_order(), ("desktop.lm", "desktop.lrmm")
        )
        manager = ModuleManager(host.registry, host.context)
        await manager.start_all()
        self.assertTrue(lm.running)
        self.assertTrue(lrmm.running)
        await manager.stop_all()
        self.assertFalse(lm.running)
        self.assertFalse(lrmm.running)

    async def test_registration_rejects_different_lm_instance(self):
        area = WorkspaceArea("main", WorkspaceRect(0, 0, 20, 20))
        lm1 = LorkspaceModule(WorkspaceConfig("w1", (area,)), FakeCaptureBackend())
        lm2 = LorkspaceModule(WorkspaceConfig("w2", (area,)), FakeCaptureBackend())
        lrmm = LRMM(lm2, FakeCursorBackend())
        with self.assertRaises(ValueError):
            register_desktop_modules(FakeHost(), lm1, lrmm)


if __name__ == "__main__":
    unittest.main()
