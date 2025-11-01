"""Event bus for inter-agent communication."""

import asyncio
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Awaitable
from dataclasses import dataclass, field
from loguru import logger


class EventType(str, Enum):
    """Event types for the trading system."""

    # Market events
    MARKET_DATA_UPDATED = "market_data_updated"
    PRICE_ALERT = "price_alert"
    ORDERBOOK_UPDATED = "orderbook_updated"

    # Trading events
    TRADE_SIGNAL_GENERATED = "trade_signal_generated"
    TRADE_OPENED = "trade_opened"
    TRADE_CLOSED = "trade_closed"
    TRADE_FAILED = "trade_failed"
    POSITION_UPDATED = "position_updated"

    # Risk events
    RISK_LIMIT_EXCEEDED = "risk_limit_exceeded"
    MARGIN_WARNING = "margin_warning"
    STOP_LOSS_TRIGGERED = "stop_loss_triggered"

    # Agent events
    AGENT_TASK_STARTED = "agent_task_started"
    AGENT_TASK_COMPLETED = "agent_task_completed"
    AGENT_TASK_FAILED = "agent_task_failed"

    # System events
    SYSTEM_ERROR = "system_error"
    SYSTEM_SHUTDOWN = "system_shutdown"


@dataclass
class Event:
    """Base event class."""

    type: EventType
    data: dict[str, Any]
    timestamp: datetime = field(default_factory=datetime.utcnow)
    source: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert event to dictionary."""
        return {
            "type": self.type.value,
            "data": self.data,
            "timestamp": self.timestamp.isoformat(),
            "source": self.source,
        }


EventHandler = Callable[[Event], Awaitable[None]]


class EventBus:
    """Async event bus for system-wide event handling."""

    def __init__(self) -> None:
        """Initialize event bus."""
        self._handlers: dict[EventType, list[EventHandler]] = {}
        self._event_history: list[Event] = []
        self._max_history = 1000

    def subscribe(self, event_type: EventType, handler: EventHandler) -> None:
        """Subscribe to an event type."""
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        self._handlers[event_type].append(handler)
        logger.debug(f"Handler subscribed to {event_type.value}")

    def unsubscribe(self, event_type: EventType, handler: EventHandler) -> None:
        """Unsubscribe from an event type."""
        if event_type in self._handlers:
            self._handlers[event_type].remove(handler)
            logger.debug(f"Handler unsubscribed from {event_type.value}")

    async def publish(self, event: Event) -> None:
        """Publish an event to all subscribers."""
        logger.info(f"Event published: {event.type.value} from {event.source}")

        # Store in history
        self._event_history.append(event)
        if len(self._event_history) > self._max_history:
            self._event_history.pop(0)

        # Call all handlers
        handlers = self._handlers.get(event.type, [])
        if handlers:
            await asyncio.gather(
                *[self._safe_call_handler(handler, event) for handler in handlers],
                return_exceptions=True
            )
        else:
            logger.warning(f"No handlers for event type: {event.type.value}")

    async def _safe_call_handler(self, handler: EventHandler, event: Event) -> None:
        """Safely call event handler with error handling."""
        try:
            await handler(event)
        except Exception as e:
            logger.error(f"Error in event handler: {e}", exc_info=True)

    def get_history(self, event_type: EventType | None = None, limit: int = 100) -> list[Event]:
        """Get event history, optionally filtered by type."""
        events = self._event_history
        if event_type:
            events = [e for e in events if e.type == event_type]
        return events[-limit:]

    def clear_history(self) -> None:
        """Clear event history."""
        self._event_history.clear()
        logger.debug("Event history cleared")


# Global event bus instance
event_bus = EventBus()
