"""Send messages through private or Terrarium graph channels."""

import json
import weakref
from typing import Any

from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.session import get_channel_registry
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.terrarium.tools.context import GroupContext, model_of_caller
from kohakuterrarium.terrarium.tools.permission import sendable_channels
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _way_to_a_new_one(context: ToolContext) -> str:
    """How the caller gets a channel that is not there; empty outside a graph."""
    environment = context.environment
    if environment is None or environment.get("terrarium_engine") is None:
        return ""
    return " If you need a new channel, make it with group_channel(action='create')."


def _check_engine_send_edge(
    context: ToolContext | None, channel_name: str
) -> tuple[bool, str | None]:
    """Authorize a topology channel using the exact runtime caller identity.

    The boolean indicates that an engine context was present and therefore must
    not fall through to a same-name private channel when identity or topology
    validation fails.
    """
    if context is None or context.environment is None:
        return False, None
    engine_ref = context.environment.get("terrarium_engine")
    engine = engine_ref() if isinstance(engine_ref, weakref.ref) else engine_ref
    if engine is None:
        return False, None

    caller_id = getattr(context, "creature_id", None)
    if not isinstance(caller_id, str) or not caller_id:
        return True, (
            "Cannot verify channel permissions without ToolContext.creature_id; "
            "legacy name-only contexts are denied."
        )
    creature = engine._creatures.get(caller_id)
    if creature is None or creature.creature_id != caller_id:
        return True, f"Unknown runtime caller {caller_id!r}; channel send denied."
    graph_id = engine._topology.creature_to_graph.get(caller_id)
    graph = engine._topology.graphs.get(graph_id or "")
    if graph is None or caller_id not in graph.creature_ids:
        return (
            True,
            f"Cannot verify graph for runtime caller {caller_id!r}; send denied.",
        )
    if channel_name not in graph.channels:
        return False, None
    sends = sendable_channels(GroupContext(engine, creature, graph))
    if channel_name in sends:
        return True, None
    return True, (
        f"You are not wired as sender on channel '{channel_name}'. "
        f"Your outgoing channels: {sorted(sends)}. "
        f"Ask the privileged creature to wire you via "
        f"group_channel(action='wire', direction='send', "
        f"channel='{channel_name}', creature_id={caller_id!r})."
    )


@register_builtin("send_message")
class SendMessageTool(BaseTool):
    """Send a message to a named channel for agent-to-agent communication."""

    works = "here"
    changes_nothing = True
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "send_message"

    @property
    def description(self) -> str:
        return (
            "Send a message to a named channel. Use it to publish results or updates "
            "to the channels listed in your prompt."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        """Send message to channel."""
        channel_name = args.get("channel", "")
        message = args.get("message", "") or args.get("content", "")
        channel_type = args.get("channel_type", "queue")
        reply_to = args.get("reply_to", None) or None

        if not channel_name:
            return ToolResult(error="Channel name is required")
        if not message:
            return ToolResult(error="Message content is required")

        # The stable creature id disambiguates self-echo filtering when display
        # names are shared.
        sender = "unknown"
        sender_id: str | None = None
        if context:
            sender = context.agent_name
            candidate_id = getattr(context, "creature_id", None)
            if isinstance(candidate_id, str) and candidate_id:
                sender_id = candidate_id

        metadata: dict[str, Any] = {}
        raw_metadata = args.get("metadata", "")
        if raw_metadata:
            try:
                metadata = (
                    json.loads(raw_metadata)
                    if isinstance(raw_metadata, str)
                    else raw_metadata
                )
            except json.JSONDecodeError:
                pass

        # Topology authorization must run before private lookup; otherwise a
        # same-name session channel could bypass the graph's send-edge constraint.
        channel = None
        chan_registry = None
        in_graph_topology, deny = _check_engine_send_edge(context, channel_name)
        if deny is not None:
            return ToolResult(error=deny)

        # A topology channel takes precedence over any same-name private channel.
        if in_graph_topology and context and context.environment:
            channel = context.environment.shared_channels.get(channel_name)
            if channel is not None:
                chan_registry = context.environment.shared_channels

        if channel is None and context and context.session:
            chan_registry = context.session.channels
            channel = chan_registry.get(channel_name)

        if channel is None and context and context.environment:
            channel = context.environment.shared_channels.get(channel_name)
            if channel is not None:
                chan_registry = context.environment.shared_channels

        # Standalone callers retain the legacy auto-creating registry.
        if channel is None and not context:
            fallback_registry = get_channel_registry()
            channel = fallback_registry.get(channel_name)
            if channel is None:
                channel = fallback_registry.get_or_create(
                    channel_name, channel_type=channel_type
                )
            chan_registry = fallback_registry

        # Context-bound callers may only use declared channels; auto-creating an
        # invented name would report success while delivering to no listener.
        if channel is None:
            shared_available: list[dict[str, str]] = []
            private_available: list[dict[str, str]] = []
            if context and context.environment:
                shared_available.extend(
                    context.environment.shared_channels.get_channel_info()
                )
            if context and context.session:
                private_available.extend(context.session.channels.get_channel_info())

            if context is not None:
                avail_lines = []
                if shared_available:
                    avail_lines.append(
                        "shared: "
                        + ", ".join(
                            f"`{c['name']}` ({c['type']})" for c in shared_available
                        )
                    )
                if private_available:
                    avail_lines.append(
                        "private: "
                        + ", ".join(
                            f"`{c['name']}` ({c['type']})" for c in private_available
                        )
                    )
                avail_str = " | ".join(avail_lines) or "none"
                return ToolResult(
                    error=(
                        f"Channel '{channel_name}' does not exist. "
                        f"Available channels — {avail_str}. "
                        "Pick one of the listed channels exactly as written; "
                        "do NOT invent a name (the tool will keep rejecting "
                        f"invented names).{_way_to_a_new_one(context)}"
                    )
                )

        msg = ChannelMessage(
            sender=sender,
            sender_id=sender_id,
            content=message,
            metadata=metadata,
            reply_to=reply_to,
            model=model_of_caller(context),
        )
        await channel.send(msg)

        logger.debug("Message sent", channel=channel_name, sender=sender)
        content_preview = message[:60].replace("\n", " ")
        return ToolResult(
            output=(
                f"Delivered to '{channel_name}' (id: {msg.message_id}). "
                f"Content: \"{content_preview}{'...' if len(message) > 60 else ''}\". "
                f"Message delivered successfully, no further action needed for this send."
            ),
            exit_code=0,
        )
