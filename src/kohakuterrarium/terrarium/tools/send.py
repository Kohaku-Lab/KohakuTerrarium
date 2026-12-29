"""``group_send`` (point-to-point) and ``send_channel`` (broadcast).

``group_send`` is fire-and-forget: it pushes a synthetic
``creature_output`` event into the target's controller queue, with a
``[direct from <source>] ...`` prompt override. There's no shared
state, no channel history, no listeners. The receiver reads it the
same way it reads an output-wire delivery.

``send_channel`` is the wired-channel broadcast equivalent: writes to
the live :class:`ChannelRegistry`, so every listener gets it and
channel history records it. An ordinary caller must be wired as a sender
on the channel; a privileged one sends on every channel of its graph.
"""

import uuid
from typing import Any

import kohakuterrarium.terrarium.tools.hooks as group_hooks
from kohakuterrarium.builtins.tool_catalog import register_builtin
from kohakuterrarium.builtins.tools.waiting import naming_the_machine
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.session.store.records.rooms import DECISION
from kohakuterrarium.session.unread_mail import until_kept
from kohakuterrarium.terrarium.attention.outside import is_outside
from kohakuterrarium.terrarium.attention.stamp import misnamed, not_heard_outside
from kohakuterrarium.terrarium.channels.channels import send_and_confirm
from kohakuterrarium.terrarium.graph.ownership import channel_users
from kohakuterrarium.terrarium.spawn.answer import HAS_RESULT, note_answer
from kohakuterrarium.terrarium.tools.across import host_link, link_of
from kohakuterrarium.terrarium.tools.common import (
    HOST_SILENT,
    err,
    missing_channel_error,
    ok,
    resolve_or_error,
    resolve_target_or_error,
)
from kohakuterrarium.terrarium.tools.context import (
    GroupContext,
    machine_label,
    machine_links,
    model_of_caller,
)
from kohakuterrarium.terrarium.tools.deliver import deliver_direct, explained
from kohakuterrarium.terrarium.tools.permission import (
    join_refusal,
    message_refusal,
    sendable_channels,
)


def _with_outside(gctx: Any, refusal: str) -> str:
    outside = ", ".join(group_hooks.outside_names(gctx.engine))
    return f"{refusal}. Outside the group: {outside}" if outside else refusal


@register_builtin("group_send")
class GroupSendTool(BaseTool):
    works = "here"

    changes_nothing = True
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "group_send"

    @property
    def description(self) -> str:
        return (
            "Send one message to one creature. Use it to hand over a task, ask or "
            "answer. Not for what several should hear - use send_channel."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "to": {"type": "string"},
                "message": {"type": "string"},
            },
            "required": ["to", "message"],
        }

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        # Registered on every engine creature; the gate is per call.
        gctx, err_result = resolve_or_error(context)
        if err_result is not None:
            return err_result
        to_id = (args.get("to") or "").strip()
        message = args.get("message")
        if not to_id or message is None:
            return err("'to' and 'message' are required")
        target, target_error = resolve_target_or_error(gctx, to_id)
        if target_error is not None:
            if group_hooks.write_outside(gctx.engine, gctx.caller, to_id, message):
                return ok({"delivered": True, "to": to_id})
            link = link_of(gctx)
            if link is None and (way := host_link(gctx)) and way.reaches_managers:
                link = way
            if link is not None:
                said = explained(gctx.caller, message, machine=link.machine)
                machines = machine_links(gctx.engine, gctx.graph.graph_id)
                sent = await naming_the_machine(
                    self.tool_name,
                    context,
                    link.send(gctx.caller, to_id, said),
                    # Where the receiver runs is only known when no other can be meant.
                    lambda: machine_label(*machines) if len(machines) == 1 else to_id,
                )
                if sent.refusal:
                    return err(_with_outside(gctx, sent.refusal))
                return ok({**sent.to_dict(), **_answered(gctx, to_id, to_id)})
            return err(_with_outside(gctx, target_error.error or ""))
        if target.creature_id == gctx.caller.creature_id:
            return err("group_send cannot target the caller itself")
        if not target.is_running:
            return err(f"target {target.name!r} is not running")
        refusal = message_refusal(gctx, target)
        if refusal:
            return err(refusal)
        said = explained(gctx.caller, message, to=target)
        deliver_direct(gctx.caller, target, said, "group_send")
        await until_kept(target.agent)
        # Generate a tracking id for the model's reference; the
        # underlying TriggerEvent doesn't carry one of its own.
        message_id = f"direct_{uuid.uuid4().hex[:12]}"
        return ok(
            {
                "delivered": True,
                "to": target.creature_id,
                "message_id": message_id,
                **_answered(gctx, target.creature_id, target.name),
            }
        )


def _answered(gctx: GroupContext, reached: str, name: str) -> dict[str, str]:
    """What the sender is told when its message is the answer that was waited for."""
    if not note_answer(gctx.engine, gctx.caller, reached):
        return {}
    return {"note": HAS_RESULT.format(creator=name)}


async def _reach_elsewhere(gctx: GroupContext, channel: str) -> ToolResult | None:
    """Bring a channel that only other machines use to a privileged caller's own.

    Returns why it could not be done. None when it is there now, or when there was
    nothing to do: messages pass once a creature of this machine uses the channel.
    """
    if not gctx.caller.is_privileged or channel_users(gctx.graph, channel):
        return None
    link = link_of(gctx)
    if link is None:
        return None
    wire = {"action": "wire", "channel": channel, "direction": "send"}
    done = await link.act(gctx.caller, "group_channel", wire)
    if done is None:
        return err(HOST_SILENT)
    return done if done.error else None


@register_builtin("send_channel")
class SendChannelTool(BaseTool):
    works = "here"

    changes_nothing = True
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "send_channel"

    @property
    def description(self) -> str:
        return (
            "Say something in a channel, where all members hear it and the user reads "
            "along. Use it to discuss, ask and tell. Not for one creature - use "
            "group_send."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "channel": {"type": "string"},
                "message": {"type": "string"},
                "metadata": {"type": "object"},
                "reply_to": {"type": "string"},
                "decision": {"type": "boolean"},
            },
            "required": ["channel", "message"],
        }

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        gctx, err_result = resolve_or_error(context)
        if err_result is not None:
            return err_result
        channel_name = (args.get("channel") or "").strip()
        message = args.get("message")
        if not channel_name or message is None:
            return err("'channel' and 'message' are required")
        unreached = await _reach_elsewhere(gctx, channel_name)
        if unreached is None:
            gctx, err_result = resolve_or_error(context)
            if err_result is not None:
                return err_result
        graph = gctx.graph
        if channel_name not in graph.channels:
            missing = unreached or missing_channel_error(graph, channel_name)
            store = getattr(gctx.engine, "_session_stores", {}).get(graph.graph_id)
            records = store.load_meta().get("channel_renames", []) if store else []
            environment = gctx.engine._environments.get(graph.graph_id)
            registry = getattr(environment, "shared_channels", None)
            renamed = channel_name
            if store is not None:
                last = next(
                    (
                        index
                        for index in range(len(records) - 1, -1, -1)
                        if isinstance(records[index], dict)
                        and records[index].get("old") == channel_name
                    ),
                    None,
                )
                if last is not None:
                    renamed = records[last].get("new")
                    for record in records[last + 1 :]:
                        if isinstance(record, dict) and record.get("old") == renamed:
                            renamed = record.get("new")
            else:
                renamed = getattr(registry, "_channel_renames", {}).get(
                    channel_name, channel_name
                )
            if (
                isinstance(renamed, str)
                and renamed != channel_name
                and renamed in graph.channels
            ):
                return err(
                    f"channel {channel_name!r} was renamed to {renamed!r}. {missing.error}"
                )
            return missing
        if unreached is not None:
            return unreached
        sends = sendable_channels(gctx)
        if channel_name not in sends:
            closed = join_refusal(gctx, (gctx.caller,), channel_name)
            return err(
                f"you are not wired as sender on {channel_name!r}; "
                f"your outgoing channels: {sorted(sends)}. "
                + (
                    closed
                    or "Join it with group_channel(action='wire', "
                    f"channel={channel_name!r}, direction='send')."
                )
            )
        env = gctx.engine._environments.get(graph.graph_id)
        registry = getattr(env, "shared_channels", None) if env is not None else None
        if registry is None:
            return err("graph has no live channel registry")
        ch = registry.get(channel_name)
        if ch is None:
            return err(f"channel {channel_name!r} not registered live")
        metadata = args.get("metadata") or {}
        metadata = dict(metadata) if isinstance(metadata, dict) else {}
        if args.get("decision") in (True, "true"):
            metadata[DECISION] = True
        reply_to = args.get("reply_to") or None
        msg = ChannelMessage(
            sender=gctx.caller.name,
            sender_id=gctx.caller.creature_id,
            content=message,
            metadata=metadata,
            reply_to=reply_to,
            model=model_of_caller(context),
        )
        hears = {cid for cid, on in graph.listen_edges.items() if channel_name in on}
        line = getattr(gctx.engine, "_broadcast_adapter", None)
        sent = await naming_the_machine(
            self.tool_name,
            context,
            send_and_confirm(ch, msg),
            lambda: ", ".join(
                map(machine_label, line.not_reached_yet(msg.message_id) if line else ())
            ),
        )
        result = {
            "channel": channel_name,
            **sent.to_dict(),
        }
        unmet = misnamed(gctx.engine, graph.graph_id, channel_name, message)
        quote = msg.quote or {}
        if not unmet and is_outside(quote.get("sender_id")):
            unmet = not_heard_outside(quote["sender"])
        if unmet:
            result["not_named"] = unmet
        if sent.held_for:
            result["note"] = (
                "These machines are away. The message waits until they are back; "
                "you are told if nobody listens there by then."
            )
        elif gctx.caller.creature_id not in hears:
            result["note"] = (
                "You do not listen on it, so answers do not reach you: action `wire` "
                "of group_channel puts you on it."
            )
        return ok(result)
