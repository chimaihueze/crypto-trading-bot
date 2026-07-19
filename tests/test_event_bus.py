import pytest

from app.events.base import Event
from app.events.event_bus import EventBus


class SampleEvent(Event):
    value: int


@pytest.mark.asyncio
async def test_publish_invokes_subscribed_handlers():
    bus = EventBus()
    received: list[int] = []

    async def handler(event: SampleEvent) -> None:
        received.append(event.value)

    bus.subscribe(SampleEvent, handler)
    await bus.publish(SampleEvent(value=7))

    assert received == [7]


@pytest.mark.asyncio
async def test_unsubscribe_stops_delivery():
    bus = EventBus()
    received: list[int] = []

    async def handler(event: SampleEvent) -> None:
        received.append(event.value)

    bus.subscribe(SampleEvent, handler)
    bus.unsubscribe(SampleEvent, handler)
    await bus.publish(SampleEvent(value=3))

    assert received == []


@pytest.mark.asyncio
async def test_handler_failure_does_not_block_others():
    bus = EventBus()
    received: list[int] = []

    async def failing_handler(event: SampleEvent) -> None:
        raise RuntimeError("boom")

    async def ok_handler(event: SampleEvent) -> None:
        received.append(event.value)

    bus.subscribe(SampleEvent, failing_handler)
    bus.subscribe(SampleEvent, ok_handler)
    await bus.publish(SampleEvent(value=11))

    assert received == [11]


@pytest.mark.asyncio
async def test_sync_handlers_are_supported():
    bus = EventBus()
    received: list[int] = []

    def handler(event: SampleEvent) -> None:
        received.append(event.value)

    bus.subscribe(SampleEvent, handler)
    await bus.publish(SampleEvent(value=4))

    assert received == [4]
