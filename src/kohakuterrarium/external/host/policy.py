"""KT policy for harness built-in tools and the user approval surface.

``pre_tool_hook`` runs the creature's ``pre_tool_execute`` plugin chain
(sandbox, permgate, budget, repeat guard, ...) without executing anything.
``request_approval`` about a tool call puts permgate's own card, and what the user
said there counts for it: "Always allow" in this session, "never ask again". Any other
question is a ``confirm`` event in the words of the harness.
"""

import uuid
from typing import Any

import kohakuterrarium.builtins.plugins.permgate.asking as asking
import kohakuterrarium.builtins.plugins.permgate.remembered as remembered
from kohakuterrarium.builtins.plugins.permgate.arguments import shown_args
from kohakuterrarium.builtins.plugins.permgate.card import (
    ALLOW,
    ALWAYS,
    DENY,
    approval_card,
)
from kohakuterrarium.external.host.output import job_of
from kohakuterrarium.external.types import ApprovalOption, HookDecision
from kohakuterrarium.modules.output.event import ACTION_TIMEOUT, OutputEvent
from kohakuterrarium.modules.plugin.base import PluginBlockError
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.work_clock import counting
from kohakuterrarium.utils.tool_names import current_tool_name
from kohakuterrarium.utils.wording.signs import signs_shown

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
                        kind=str(rest.get("kind") or ""),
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

    def _init_policy_state(self) -> None:
        # What "Always allow" let through where no session can keep it.
        self._always_allowed: set[str] = set()

    async def pre_tool_hook(
        self,
        name: str,
        args: dict[str, Any],
        *,
        call_id: str = "",
        call_name: str = "",
    ) -> HookDecision:
        """Ask KT's ``pre_tool_execute`` plugins about a harness built-in tool call.

        Name built-ins after the KT tool they resemble (``bash``, ``read``,
        ``write``...) so path- and command-aware plugins apply their rules. They hear
        ``harness=True``: KT does not run the call. ``agreed`` in the answer says that
        the user allowed this very call, so the harness need not ask again.
        ``call_id`` and ``call_name`` are what ``emit_activity`` has as ``id`` and
        ``name`` of the call: its row then shows what the user said.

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
        said_yes: list[bool] = []
        try:
            with self._call_runs(), counting(creature._turn_waits):
                value = await plugins.run_pre_hooks(
                    "pre_tool_execute",
                    dict(original),
                    tool_name=name,
                    tool=creature.registry.get_tool(name),
                    job_id=job_of(call_name or name, call_id),
                    context=context,
                    harness=True,
                    agreed=lambda: said_yes.append(True),
                )
        except PluginBlockError as block:
            return HookDecision("deny", original, str(block))
        if isinstance(value, dict) and value != original:
            return HookDecision("modify", value, agreed=bool(said_yes))
        return HookDecision("allow", original, agreed=bool(said_yes))

    async def request_approval(
        self,
        title: str,
        details: str,
        options: list[Any],
        *,
        default: str | None = None,
        timeout_s: float | None = None,
        tool: str = "",
        args: dict[str, Any] | None = None,
        call_id: str = "",
        call_name: str = "",
    ) -> str:
        """Ask the user to pick one option; returns its id.

        ``options`` are ids, ``{"id", "label", "style", "kind"}`` dicts or
        :class:`ApprovalOption`. Without an answer (timeout, superseded) the
        ``default`` id is returned, the last option when not given.

        A question about a tool call names ``tool`` and ``args`` as ``pre_tool_hook``
        takes them, and options of the kinds ``allow_once`` and ``reject_once``: KT then
        asks in the language of the user, and not at all where they allowed such calls.
        ``call_id`` and ``call_name`` are as for ``pre_tool_hook``.

        Raises:
            ExternalCreatureUnsupportedError: ``approvals`` is not declared.
        """
        self._require("approvals", "request_approval")
        choices = _options(options)
        ids = [choice.id for choice in choices]
        fallback = default if default in ids else ids[-1]
        by_kind = {choice.kind: choice.id for choice in reversed(choices)}
        if tool and "allow_once" in by_kind and "reject_once" in by_kind:
            job_id = job_of(call_name or tool, call_id)
            return await self._ask_about_call(
                tool, args or {}, choices, by_kind, fallback, timeout_s, job_id
            )
        await self._flush_thoughts()
        await self.creature._flush_output()
        event = OutputEvent(
            type="confirm",
            interactive=True,
            surface="modal",
            id=f"external_{uuid.uuid4().hex[:12]}",
            timeout_s=timeout_s,
            payload={
                "prompt": signs_shown(title),
                "detail": signs_shown(details),
                "options": [
                    {"id": c.id, "label": c.label or c.id, "style": c.style}
                    for c in choices
                ],
                "default": fallback,
            },
        )
        action = await self._answer_to(event, timeout_s)
        if action in ids:
            return action
        return self._unanswered(action, fallback)

    async def _ask_about_call(
        self,
        tool: str,
        args: dict[str, Any],
        choices: list[ApprovalOption],
        by_kind: dict[str, str],
        fallback: str,
        timeout_s: float | None,
        job_id: str,
    ) -> str:
        """The id the harness has for what the user says to a call of ``tool``."""
        creature = self.creature
        source = remembered.context_of(creature)
        name = current_tool_name(tool)

        def still_asks() -> bool:
            always = (*self._always_allowed, *remembered.allowed_tools(source))
            return not (asking.never_asks(source) or remembered.covers(always, name))

        allowed, denied = by_kind["allow_once"], by_kind["reject_once"]
        if not still_asks():
            return allowed
        await self._flush_thoughts()
        await creature._flush_output()
        choice_file = asking.file_for(source)
        event = approval_card(
            name,
            shown_args(args),
            always=remembered.kind_of(name),
            ends_asking=asking.reach_of(source) if choice_file is not None else "",
            cwd=str(source.working_dir),
            job_id=job_id,
            timeout_s=timeout_s,
        )
        # "Always" is KT's own here, so that it can be taken back in Settings.
        event.payload["options"] += [
            {"id": one.id, "label": one.label or one.id, "style": one.style}
            for one in choices
            if one.kind not in ("allow_once", "allow_always", "reject_once")
        ]
        event.payload["default"] = {allowed: ALLOW, denied: DENY}.get(
            fallback, fallback
        )
        with asking.on_screen(event.id, still_asks, creature.output_router):
            action = await self._answer_to(event, timeout_s)
        kind = remembered.kind_of(name)
        if action == ALWAYS and not remembered.allow(source, kind):
            self._always_allowed.add(kind)
        if action == ALWAYS:
            asking.let_through()
        elif action == asking.NEVER_ASK and choice_file is not None:
            asking.never_ask_again(source, choice_file, event.id)
        match action:
            case "allow_once" | "allow_session" | asking.NEVER_ASK:
                return allowed
            case "deny":
                return denied
        if action in {choice.id for choice in choices}:
            return action
        return self._unanswered(action, fallback)

    async def _answer_to(self, event: OutputEvent, timeout_s: float | None) -> str:
        """What the user pressed; the time limit of the turn stands still meanwhile."""
        creature = self.creature
        with self._call_runs(), counting(creature._turn_waits):
            reply = await creature.output_router.emit_and_wait(
                event, timeout_s=timeout_s
            )
        return getattr(reply, "action_id", ACTION_TIMEOUT)

    def _unanswered(self, action: str, fallback: str) -> str:
        logger.info(
            "External approval unanswered; using default",
            creature=self.creature.config.name,
            action=action,
        )
        return fallback
