import asyncio
import unittest
from datetime import datetime

from hea.core.events import Event, EventBus, EventBusClosed, EventQueueFull


class EventTests(unittest.IsolatedAsyncioTestCase):
    async def test_event_requires_timezone_aware_timestamp(self):
        with self.assertRaises(ValueError):
            Event(event_type="test.event", occurred_at=datetime.now())

    async def test_publish_and_filter(self):
        bus = EventBus()
        await bus.start()
        sub = await bus.subscribe({"alpha"})
        delivered = await bus.publish(Event.create("alpha", {"value": 7}))
        self.assertEqual(delivered, 1)
        event = await sub.get()
        self.assertEqual(event.payload["value"], 7)
        await sub.close()
        await bus.close()

    async def test_no_matching_subscriber(self):
        bus = EventBus()
        await bus.start()
        sub = await bus.subscribe({"other"})
        delivered = await bus.publish(Event.create("alpha"))
        self.assertEqual(delivered, 0)
        await sub.close()
        await bus.close()

    async def test_bounded_queue_applies_backpressure(self):
        bus = EventBus(queue_capacity=1, publish_timeout_seconds=0.02)
        await bus.start()
        sub = await bus.subscribe({"test"})
        await bus.publish(Event.create("test", {"n": 1}))
        with self.assertRaises(EventQueueFull):
            await bus.publish(Event.create("test", {"n": 2}))
        await sub.close()
        await bus.close()

    async def test_closed_full_subscription_drains_then_terminates(self):
        bus = EventBus(queue_capacity=1)
        await bus.start()
        sub = await bus.subscribe({"test"})
        await bus.publish(Event.create("test", {"n": 1}))
        await sub.close()
        event = await sub.get()
        self.assertEqual(event.payload["n"], 1)
        with self.assertRaises(EventBusClosed):
            await sub.get()
        await bus.close()

    async def test_publish_after_close_fails(self):
        bus = EventBus()
        await bus.start()
        await bus.close()
        with self.assertRaises(EventBusClosed):
            await bus.publish(Event.create("test"))


if __name__ == "__main__":
    unittest.main()
