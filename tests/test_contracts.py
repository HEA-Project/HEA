import unittest

from hea.core.contracts import ContractRegistry, EventContract, EventContractError
from hea.core.events import Event, EventBus


class ContractTests(unittest.IsolatedAsyncioTestCase):
    def test_valid_contract_payload(self):
        contract = EventContract("sample.created", required_fields={"count": int}, optional_fields={"label": str})
        contract.validate({"count": 3, "label": "ok"})

    def test_missing_required_field_is_rejected(self):
        contract = EventContract("sample.created", required_fields={"count": int})
        with self.assertRaises(EventContractError):
            contract.validate({})

    def test_wrong_type_and_bool_as_int_are_rejected(self):
        contract = EventContract("sample.created", required_fields={"count": int})
        with self.assertRaises(EventContractError):
            contract.validate({"count": "three"})
        with self.assertRaises(EventContractError):
            contract.validate({"count": True})

    def test_unknown_fields_are_rejected(self):
        contract = EventContract("sample.created", required_fields={"count": int})
        with self.assertRaises(EventContractError):
            contract.validate({"count": 1, "unexpected": 2})

    def test_payload_size_is_bounded(self):
        contract = EventContract("sample.created", required_fields={"text": str}, max_payload_bytes=8)
        with self.assertRaises(EventContractError):
            contract.validate({"text": "this is too long"})

    async def test_event_bus_enforces_registered_contract(self):
        registry = ContractRegistry()
        registry.register(EventContract("allowed.event", required_fields={"value": int}))
        registry.seal()
        bus = EventBus(contracts=registry)
        await bus.start()
        with self.assertRaises(EventContractError):
            await bus.publish(Event.create("not.registered"))
        with self.assertRaises(EventContractError):
            await bus.publish(Event.create("allowed.event", {"value": "bad"}))
        sub = await bus.subscribe({"allowed.event"})
        self.assertEqual(await bus.publish(Event.create("allowed.event", {"value": 5})), 1)
        self.assertEqual((await sub.get()).payload["value"], 5)
        await sub.close()
        await bus.close()

    def test_invalid_type_declaration_is_rejected(self):
        with self.assertRaises(ValueError):
            EventContract("invalid", required_fields={"value": "integer"})

    def test_registry_cannot_be_modified_after_seal(self):
        registry = ContractRegistry()
        registry.register(EventContract("one"))
        registry.seal()
        with self.assertRaises(EventContractError):
            registry.register(EventContract("two"))


if __name__ == "__main__":
    unittest.main()
