import unittest

from hea.core.config import HEAConfig, HostConfig, EventBusConfig
from hea.core.host import Host, HostState
from hea.core.contracts import EventContract, EventContractError
from hea.core.events import Event


class HostTests(unittest.IsolatedAsyncioTestCase):
    async def test_start_and_stop(self):
        host = Host(HEAConfig(host=HostConfig(name="HEA-Test"), event_bus=EventBusConfig()))
        self.assertEqual(host.state, HostState.STOPPED)
        await host.start()
        self.assertEqual(host.state, HostState.RUNNING)
        self.assertTrue(host.health()["healthy"])
        await host.stop()
        self.assertEqual(host.state, HostState.STOPPED)
        self.assertFalse(host.health()["healthy"])

    async def test_module_contract_can_be_registered_before_start(self):
        host = Host(HEAConfig())
        host.register_event_contract(EventContract("module.ready", required_fields={"module": str}))
        await host.start()
        self.assertEqual(len(host.contract_registry.contracts()), 3)
        await host.stop()

    async def test_host_event_bus_rejects_unregistered_event(self):
        host = Host(HEAConfig())
        await host.start()
        with self.assertRaises(EventContractError):
            await host.event_bus.publish(Event.create("unregistered.event"))
        await host.stop()

    async def test_module_contract_cannot_be_registered_after_start(self):
        host = Host(HEAConfig())
        await host.start()
        with self.assertRaises(RuntimeError):
            host.register_event_contract(EventContract("late.event"))
        await host.stop()

    async def test_start_is_idempotent_while_running(self):
        host = Host(HEAConfig())
        await host.start()
        await host.start()
        self.assertEqual(host.state, HostState.RUNNING)
        await host.stop()

    async def test_host_instance_cannot_restart_after_shutdown(self):
        host = Host(HEAConfig())
        await host.start()
        await host.stop()
        with self.assertRaises(RuntimeError):
            await host.start()

    async def test_stop_is_idempotent_when_stopped(self):
        host = Host(HEAConfig())
        await host.stop()
        self.assertEqual(host.state, HostState.STOPPED)


if __name__ == "__main__":
    unittest.main()
