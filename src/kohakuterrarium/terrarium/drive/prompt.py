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
    "A drive is a durable commitment that starts turns of yours until it is over. "
    "Its objective and id come with the event that starts the turn: act on it with "
    "your normal tools, and look drives up only when something is missing there.\n"
    "- Report material progress, and what blocks you, with evidence. Completed and "
    "failed are proposals with evidence that may be verified.\n"
    "- When nothing can be done until something happens, set the drive 'waiting', or "
    "'blocked' when you need the user, instead of ending one turn after another "
    "with nothing done.\n"
    "- You set the status of your own drives and of those of creatures below you. On "
    "one that somebody else assigned to you, you set 'waiting', 'blocked' and "
    "'active'; the rest is up to its owner or a privileged creature.\n"
    "- 'active' makes a waiting, blocked, paused or cancelled drive run again, "
    "whoever stopped it; drive_status says who did and when.\n"
    "- A drive that comes again may follow an attempt with side effects: look at the "
    "state before you repeat any.\n"
    "- A spent budget stops a drive without completing it. Say where it stands; it "
    "goes on when its owner raises the budget and wakes it."
)


class DriveRuntimePromptPlugin(BasePlugin):
    """Add generic and registration-specific Drive guidance to the prompt."""

    name = "drive_runtime"
    listed = False
    description = "Bounded Drive runtime guidance from enabled registrations."
    # Runtime guidance belongs after tool instructions and before framework hints.
    priority = 55

    def __init__(self, snapshot: EnabledRegistrySnapshot | None = None) -> None:
        super().__init__()
        self._snapshot = snapshot
        self._on_user_turn: Callable[[], Awaitable[None]] | None = None
        self._on_other_turn: Callable[[], None] | None = None
        self._on_stop: Callable[[], Awaitable[None]] | None = None

    def set_turn_callbacks(
        self,
        on_user: Callable[[], Awaitable[None]],
        on_other: Callable[[], None],
        on_stop: Callable[[], Awaitable[None]],
    ) -> None:
        """Set what runs when a turn opens on the user's own input, when one opens on
        anything but a drive, and when the user stops the creature."""
        self._on_user_turn, self._on_other_turn = on_user, on_other
        self._on_stop = on_stop

    async def on_event(self, event: Any) -> None:
        if self._on_other_turn is not None and not event.type.startswith("drive_"):
            self._on_other_turn()
        if self._on_user_turn is not None and event.type == "user_input":
            await self._on_user_turn()

    async def on_interrupt(self) -> None:
        if self._on_stop is not None:
            await self._on_stop()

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
