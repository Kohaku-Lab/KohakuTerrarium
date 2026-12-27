"""Where the tools of a creature work: on the computer it lives on, or at another place."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.core.agent.turn.course import REACHING
from kohakuterrarium.errors import KTError
from kohakuterrarium.modules.plugin.base import PluginLockedError
from kohakuterrarium.skills import discover_skills
from kohakuterrarium.skills.settings import resolve_skill_roots
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.guard import FileReadState
from kohakuterrarium.utils.limits import limits_of, runs_code
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.mobile_sandbox import default_workdir

logger = get_logger(__name__)

open_hands = deferred("kohakuterrarium.hypha.opening:open_hands")
place_section = deferred("kohakuterrarium.hypha.told:place_section")

# The activity that tells clients of the place and its line.
PLACE_ACTIVITY = "works_at"


class AgentPlaceMixin:
    """The place of a creature, which it reaches at its start and may change later."""

    config: Any
    executor: Any
    registry: Any
    loop: Any
    # Called when the place or its line is another.
    on_place: Callable[[], None] | None = None

    @property
    def hands(self) -> Any:
        """What works at another place for this creature; None when it works here."""
        return getattr(getattr(self, "executor", None), "hands", None)

    def _open_place(self) -> Any:
        """The hands of a config that names a place, for the registry, which takes other
        tools with them; None for a creature that works here.

        At a place that is closed to its account a creature has no tools of there, and
        none of here instead.
        """
        self._reaching: asyncio.Task | None = None
        if not self.config.works_at:
            return None
        return open_hands(self, self.config.works_at, closed_too=True)

    def _init_place(self) -> Path | None:
        """Give the executor the hands of the registry; the folder that stands here for
        the one there."""
        if self.registry.hands is None:
            return None
        self._use_hands(self.registry.hands)
        return self.registry.hands.project.folder

    def _use_hands(self, hands: Any) -> None:
        self.executor.hands = self.registry.hands = hands
        if hands is not None:
            hands.on_change = self._tell_place
            hands.on_project = self._follow_project_there
            hands.on_known = self._know_place

    @property
    def told_folder(self) -> str:
        """The working folder as the model and the user know it."""
        if self.hands is not None:
            return self.hands.folder
        return str(self.executor._working_dir) if self.executor else ""

    @property
    def place_note(self) -> str:
        """What the prompt says about another place; empty for a creature that works
        here."""
        return "" if self.hands is None else place_section(self.hands)

    def place_facts(self) -> dict[str, Any] | None:
        """The place and its line for clients; None for this computer."""
        if self.hands is None:
            return None
        tools = [self.registry.get_tool(name) for name in self.registry.list_tools()]
        return {
            **self.hands.to_dict(),
            # At a closed place the reason tells of the others too.
            "off": [] if self.hands.closed else self.hands.off(tools),
            "undecided": self.hands.undecided(tools),
        }

    def _tell_place(self) -> None:
        router = getattr(self, "output_router", None)
        if router is not None and self.hands is not None:
            told = {"works_at": self.hands.to_dict()}
            router.notify_activity(PLACE_ACTIVITY, "", told)
        if self.on_place is not None:
            self.on_place()

    def _know_place(self) -> None:
        """The place answers for the first time, perhaps long after the start."""
        if self.has_started:
            self.refresh_system_prompt()

    def _follow_project_there(self) -> None:
        """Take in the skills and sub-agents of the project as they are now."""
        folder = Path(self.executor._working_dir)
        for skill in discover_skills(
            roots=resolve_skill_roots(self.config.package_config_refs),
            cwd=folder,
            agent_path=None,
        ):
            if skill.origin == "project":
                self.skills.add(skill)
        self.refresh_project_subagents()
        if self.has_started:
            self.follow_plugin_prompts()

    # -- the start and the end --------------------------------------------

    def reach_place(self) -> None:
        """Open the line beside the start; the first turn waits until it stands or has
        failed, so that its prompt says what is there."""
        if self.hands is None:
            return
        self.loop.hold(REACHING)
        self._reaching = asyncio.create_task(
            self._reach(self.hands), name=f"reach_place_{self.config.name}"
        )

    async def _reach(self, hands: Any) -> None:
        try:
            await hands.connect()
        except (KTError, OSError, asyncio.TimeoutError) as error:
            logger.warning(
                "A place was not reached", place=hands.place.base, error=str(error)
            )
        finally:
            if hands is self.hands:
                self.refresh_system_prompt()
                self._tell_place()
            self.loop.let_go(REACHING)

    def leave_place(self) -> None:
        """The creature ends; what it runs there ends with its calls."""
        if self._reaching is not None:
            self._reaching.cancel()
        if self.hands is not None:
            self.hands.close()

    # -- another place ----------------------------------------------------

    async def work_at(
        self, place: str, *, folder: str = "", packages: bool | None = None
    ) -> dict[str, Any] | None:
        """Let the tools work at ``place`` from now on; empty for this computer, there in
        ``folder``.

        The new place is reached first: when that fails nothing changes and the reason is
        raised. ``packages`` lets tools of packages that say nothing run here.
        """
        self.workspace.require_input_available()
        if getattr(self, "running_turn", None) is not None:
            raise RuntimeError(
                "Cannot change the place while the creature is working. Stop it first."
            )
        pinned = self.plugins.working_dir_pinned_by() if self.plugins else None
        if pinned:
            raise PluginLockedError(
                f"the place is pinned by the locked {pinned!r} plugin"
            )
        former, hands = self.hands, None
        packages_before = self.config.package_tools_here
        if packages is not None:
            self.config.package_tools_here = packages
        if place:
            hands = open_hands(self, place)
            try:
                await hands.connect()
            except BaseException:
                self.config.package_tools_here = packages_before
                hands.close()
                raise
            folder = str(hands.project.folder)
        self._use_hands(hands)
        self._drop_closed_tools()
        self.config.works_at = hands.place.written if hands else ""
        if former is not None:
            former.close()
        reads = FileReadState() if hands is None else hands.reads
        reads.on_read = getattr(self._file_read_state, "on_read", None)
        self.workspace.set(folder or default_workdir())
        # What was read on the one computer says nothing about files of the other.
        self._file_read_state = self.executor._file_read_state = reads
        if reads.on_read is not None:
            reads.on_read()
        self.refresh_system_prompt()
        if self.config.mcp_servers and (mcp := getattr(self, "_mcp_start", None)):
            await mcp.at_another_place()
        self._tell_place()
        return self.place_facts()

    def _drop_closed_tools(self) -> None:
        """Take away what an account without commands has at another place only."""
        if limits_of(self) is None:
            return
        for name in self.registry.list_tools():
            tool = self.registry.get_tool(name)
            away = self.hands is not None and self.hands.runs(tool) == "there"
            if runs_code(tool) and not away:
                self.registry.unregister_tool(name)
                self.executor.unregister_tool(name)
                self.registry.left_out.add(name)

    def let_package_tools(self, allowed: bool) -> None:
        """Whether tools of packages that say nothing may run on this computer."""
        self.config.package_tools_here = allowed
        if self.hands is not None:
            self.hands.packages_too = allowed
            self.refresh_system_prompt()
            self._tell_place()


__all__ = ["PLACE_ACTIVITY", "AgentPlaceMixin"]
