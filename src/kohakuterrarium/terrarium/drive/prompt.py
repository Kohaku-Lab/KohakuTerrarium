"""Contribute bounded Drive guidance to creature system prompts.

The plugin combines a generic Drive contract with normalized prose from enabled
registrations in stable name order. Current Drive records stay out of the system
prompt and arrive through event projections or status tools instead.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from kohakuterrarium.core.tools.gate import all_put_aside
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginContext
from kohakuterrarium.terrarium.drive.snapshot.snapshot import EnabledRegistrySnapshot
from kohakuterrarium.terrarium.drive.tools.self_service import SELF_SERVICE_TOOL_NAMES

# This contract stays kind-agnostic and bounded because registration-specific
# guidance is appended separately.
_GENERIC_CONTRACT = (
    "## Drive runtime\n"
    "A drive is a durable, assignable commitment the runtime delivers to you as "
    "an ordinary event. You interpret it, act with your normal tools, and report "
    "outcomes — the runtime owns identity, delivery, and recovery.\n"
    "- Ownership: you may create your own drives and set the status of yours and "
    "of those of creatures below you. A drive owned by someone else and assigned "
    "to you permits reports, proposals and these statuses: 'waiting', 'blocked' "
    "(when you need the user) and 'active'. Every other control needs the owner "
    "or a privileged creature.\n"
    "- Resuming: 'active' makes a waiting, blocked, paused or cancelled drive run "
    "again, whoever stopped it; drive_status says who did and when.\n"
    "- Recovery: a redelivered drive may follow an attempt that already ran side "
    "effects. Inspect current state and reconcile before repeating actions.\n"
    "- Delivery: the active Drive's projected objective and identity arrive in "
    "the event that starts the turn. Act on that projection directly; do not begin "
    "by listing or inspecting Drives unless required information is actually missing.\n"
    "- Progress: report material progress with evidence rather than narrating.\n"
    "- Completion: propose completion or failure with evidence for verification; "
    "do not assert a terminal outcome yourself.\n"
    "- Budgets: obey declared budgets; exhausting a budget stops continuation "
    "without changing the drive's status — it never completes and never resumes "
    "on its own. To go on, raise the budget and wake it."
)


class DriveRuntimePromptPlugin(BasePlugin):
    """Add generic and registration-specific Drive guidance to the prompt."""

    name = "drive_runtime"
    description = "Bounded Drive runtime guidance from enabled registrations."
    # Runtime guidance belongs after tool instructions and before framework hints.
    priority = 55

    def __init__(self, snapshot: EnabledRegistrySnapshot | None = None) -> None:
        super().__init__()
        self._snapshot = snapshot
        self._on_user_turn: Callable[[], Awaitable[None]] | None = None
        self._on_other_turn: Callable[[], None] | None = None

    def set_turn_callbacks(
        self, on_user: Callable[[], Awaitable[None]], on_other: Callable[[], None]
    ) -> None:
        """Set what runs when a turn opens on the user's own input, and what runs
        when one opens on anything but a drive."""
        self._on_user_turn, self._on_other_turn = on_user, on_other

    async def on_event(self, event: Any) -> None:
        if self._on_other_turn is not None and not event.type.startswith("drive_"):
            self._on_other_turn()
        if self._on_user_turn is not None and event.type == "user_input":
            await self._on_user_turn()

    def set_snapshot(self, snapshot: EnabledRegistrySnapshot | None) -> None:
        """Replace the enabled-registration snapshot used for prompt content."""
        self._snapshot = snapshot

    def get_prompt_content(self, context: PluginContext) -> str | None:
        if all_put_aside(context.host_agent, SELF_SERVICE_TOOL_NAMES):
            return None
        parts: list[str] = [_GENERIC_CONTRACT]
        snapshot = self._snapshot
        if snapshot is not None:
            for name, text in snapshot.prompt_contributions():
                parts.append(f"### Drive kind: {name}\n{text}")
        return "\n\n".join(parts)

    def runtime_services(self, context: Any) -> dict[str, Any]:
        # The graph environment owns the Drive service handle, so this plugin
        # exposes no per-call runtime services.
        return {}


__all__ = ["DriveRuntimePromptPlugin"]
