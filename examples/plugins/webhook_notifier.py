"""Webhook Notifier Plugin — send HTTP webhooks on key agent events.

Demonstrates:
  - Callbacks: on_agent_start/stop, on_turn_end, on_interrupt, on_compact_start/end
  - PluginContext: the name and the current model of the creature
  - Async HTTP: use httpx for non-blocking webhook delivery

Usage in config.yaml:
    plugins:
      - name: webhook_notifier
        type: custom
        module: ./plugins/webhook_notifier.py
        class: WebhookNotifierPlugin
        options:
          url: "https://hooks.example.com/agent-events"
          events: [agent_start, agent_stop, turn_end, interrupt, compact]
"""

from typing import Any

import httpx

from kohakuterrarium.modules.plugin.base import BasePlugin, PluginContext
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class WebhookNotifierPlugin(BasePlugin):
    """Send a webhook for each selected event."""

    name = "webhook_notifier"
    priority = 99  # Late observation captures the final lifecycle state.

    def __init__(
        self,
        url: str = "",
        events: tuple[str, ...] = ("agent_start", "agent_stop"),
    ):
        super().__init__()
        self._url = url
        self._enabled_events = set(events)
        self._ctx: PluginContext | None = None

    async def _send(self, event_type: str, data: dict | None = None) -> None:
        """Deliver one enabled webhook without propagating transport failures."""
        if event_type not in self._enabled_events:
            return
        if not self._url:
            logger.debug("Webhook skipped (no URL)", event=event_type)
            return

        payload = {
            "event": event_type,
            "agent": self._ctx.agent_name if self._ctx else "",
            **(data or {}),
        }

        # A failed delivery must not stop the agent.
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.post(self._url, json=payload)
                logger.debug("Webhook sent", event=event_type, status=resp.status_code)
        except Exception as e:
            logger.warning("Webhook failed", event=event_type, error=str(e))

    async def on_load(self, context: PluginContext) -> None:
        self._ctx = context

    async def on_agent_start(self) -> None:
        """Notify listeners that the agent started, and with which model."""
        await self._send("agent_start", {"model": self._ctx.model if self._ctx else ""})

    async def on_agent_stop(self) -> None:
        """Notify listeners that the agent is stopping."""
        await self._send("agent_stop")

    async def on_turn_end(self, event: Any, interrupted: bool) -> None:
        """Notify listeners that a turn is over, and what had started it."""
        await self._send(
            "turn_end", {"started_by": str(event.type), "interrupted": interrupted}
        )

    async def on_interrupt(self) -> None:
        """Notify listeners that the active operation was interrupted."""
        await self._send("interrupt")

    async def on_compact_start(self, context_length: int) -> None:
        """Notify that compaction starts; returning False would call it off."""
        await self._send(
            "compact", {"context_length": context_length, "phase": "start"}
        )

    async def on_compact_end(self, summary: str, messages_removed: int) -> None:
        """Notify that compaction is over."""
        await self._send(
            "compact",
            {"phase": "end", "messages_removed": messages_removed},
        )
