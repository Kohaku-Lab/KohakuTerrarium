"""KT policy for harness built-in tools and the user approval surface.

``pre_tool_hook`` runs the creature's ``pre_tool_execute`` plugin chain
(sandbox, permgate, budget, repeat guard, ...) without executing anything.
``request_approval`` uses the same interactive ``confirm`` event permgate uses,
so every UI that answers permgate answers the harness too.
"""

import uuid
from typing import Any

from kohakuterrarium.external.types import ApprovalOption, HookDecision
from kohakuterrarium.modules.output.event import ACTION_TIMEOUT, OutputEvent
from kohakuterrarium.modules.plugin.base import PluginBlockError
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.work_clock import counting

logger = get_logger(__name__)


def _options(options: list[Any]) -> list[ApprovalOption]:
    normalized: list[ApprovalOption] = []
    for option in options:
        match option:
            case ApprovalOption():
                normalized.append(option)
            case str():
                normalized.append(ApprovalOption(id=option, label=option))
            case {"id": option_id, **rest}:
                normalized.append(
                    ApprovalOption(
                        id=str(option_id),
                        label=str(rest.get("label") or option_id),
                        style=str(rest.get("style") or "secondary"),
                    )
                )
            case _:
                raise ValueError(f"Unsupported approval option {option!r}")
    if not normalized:
        raise ValueError("request_approval needs at least one option")
    return normalized


class HostPolicyMixin:
    """``pre_tool_hook`` and ``request_approval``."""

    creature: Any

    async def pre_tool_hook(self, name: str, args: dict[str, Any]) -> HookDecision:
        """Ask KT's ``pre_tool_execute`` plugins about a harness built-in tool call.

        Name built-ins after the KT tool they resemble (``bash``, ``read``,
        ``write``...) so path- and command-aware plugins apply their rules. They hear
        ``harness=True``: KT does not run the call.

        Raises:
            ExternalCreatureUnsupportedError: ``plugin_hooks`` is not declared.
        """
        self._require("plugin_hooks", "pre_tool_hook")
        creature = self.creature
        plugins = creature.plugins
        original = dict(args or {})
        if plugins is None or not plugins._plugins:
            return HookDecision("allow", original)
        try:
            context = creature.executor._build_tool_context()
        except Exception:
            context = None
        try:
            with self._call_runs(), counting(creature._turn_waits):
                value = await plugins.run_pre_hooks(
                    "pre_tool_execute",
                    dict(original),
                    tool_name=name,
                    tool=creature.registry.get_tool(name),
                    job_id=f"{name}_{uuid.uuid4().hex[:8]}",
                    context=context,
                    harness=True,
                )
        except PluginBlockError as block:
            return HookDecision("deny", original, str(block))
        if isinstance(value, dict) and value != original:
            return HookDecision("modify", value)
        return HookDecision("allow", original)

    async def request_approval(
        self,
        title: str,
        details: str,
        options: list[Any],
        *,
        default: str | None = None,
        timeout_s: float | None = None,
    ) -> str:
        """Ask the user to pick one option; returns its id.

        ``options`` are ids, ``{"id", "label", "style"}`` dicts or
        :class:`ApprovalOption`. Without an answer (timeout, superseded) the
        ``default`` id is returned, the last option when not given.

        Raises:
            ExternalCreatureUnsupportedError: ``approvals`` is not declared.
        """
        self._require("approvals", "request_approval")
        choices = _options(options)
        ids = [choice.id for choice in choices]
        fallback = default if default in ids else ids[-1]
        await self._flush_thoughts()
        await self.creature._flush_output()
        event = OutputEvent(
            type="confirm",
            interactive=True,
            surface="modal",
            id=f"external_{uuid.uuid4().hex[:12]}",
            timeout_s=timeout_s,
            payload={
                "prompt": title,
                "detail": details,
                "options": [
                    {"id": c.id, "label": c.label or c.id, "style": c.style}
                    for c in choices
                ],
                "default": fallback,
            },
        )
        with self._call_runs(), counting(self.creature._turn_waits):
            reply = await self.creature.output_router.emit_and_wait(
                event, timeout_s=timeout_s
            )
        action = getattr(reply, "action_id", ACTION_TIMEOUT)
        if action in ids:
            return action
        logger.info(
            "External approval unanswered; using default",
            creature=self.creature.config.name,
            action=action,
        )
        return fallback
