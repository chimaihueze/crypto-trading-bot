import asyncio
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import TypeVar, cast

from loguru import logger

from app.events.base import Event

TEvent = TypeVar("TEvent", bound=Event)
EventHandler = Callable[[Event], Awaitable[None]]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[type[Event], list[EventHandler]] = defaultdict(list)

    def subscribe(
        self,
        event_type: type[TEvent],
        handler: Callable[[TEvent], Awaitable[None]],
    ) -> None:
        # Safe: publish only dispatches when isinstance(event, event_type).
        self._handlers[event_type].append(cast(EventHandler, handler))

    def unsubscribe(
        self,
        event_type: type[TEvent],
        handler: Callable[[TEvent], Awaitable[None]],
    ) -> None:
        handlers = self._handlers.get(event_type)
        if not handlers:
            return

        typed_handler = cast(EventHandler, handler)
        if typed_handler in handlers:
            handlers.remove(typed_handler)

    async def publish(self, event: Event) -> None:
        handlers = self._get_handlers(event)
        if not handlers:
            return

        await asyncio.gather(
            *[self._execute_handler(handler, event) for handler in handlers]
        )

    def _get_handlers(self, event: Event) -> list[EventHandler]:
        handlers: list[EventHandler] = []

        for event_type, registered_handlers in self._handlers.items():
            if isinstance(event, event_type):
                handlers.extend(registered_handlers)
        return handlers

    async def _execute_handler(self, handler: EventHandler, event: Event) -> None:
        try:
            await handler(event)
        except Exception as exc:
            logger.info(f"Event handler failed: {exc}")
