"""What tells a node process that it may run something else than its host knows."""

import asyncio
import os
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from kohakuterrarium.core.given.played.converter.here import CONVERTER
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.llm.profiles.backends import profiles_path
from kohakuterrarium.terrarium.creature.kept_inputs import has_input
from kohakuterrarium.terrarium.creature.ops import agent_live_job_ids
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.events import EngineEvent
from kohakuterrarium.terrarium.service.limited import unlimited_type
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger

browser = deferred_module("kohakuterrarium.browser.program.here")
computer = deferred_module("kohakuterrarium.computer.settings")

logger = get_logger(__name__)

# What was heard of may still go on: it is looked at for so long after it.
AFTER_SECONDS = 5.0
# How often everything is read of which nobody told anything.
SELDOM_SECONDS = 15.0

# The requests that only read. One that is not named here may change something, as may
# ``job_read``: its answer can be the end of a long operation.
_READING = {
    "terrarium.events": {"start_subscribe", "cancel_stream"},
    "terrarium.files": {"list", "stat", "read"},
    "terrarium.node": {"job_list"},
    "terrarium.runtime": {
        "attach_policies",
        "channel_history",
        "chat_branches",
        "chat_history",
        "command_inventory",
        "creature_status",
        "drive_get",
        "drive_list",
        "drive_list_audit",
        "drive_list_deliveries",
        "drive_list_progress",
        "drive_list_registrations",
        "drive_runtime_status",
        "get_creature_info",
        "get_env",
        "get_graph",
        "get_module_options",
        "get_native_tool_options",
        "get_scratchpad",
        "get_system_prompt",
        "get_working_dir",
        "list_channels",
        "list_creatures",
        "list_graphs",
        "list_jobs",
        "list_modules",
        "list_output_wiring",
        "list_plugins",
        "list_triggers",
        "native_tool_inventory",
        "node_id",
        "runtime_graph_snapshot",
        "session_attach_policies",
        "status_snapshot",
        "workspace_changes",
        "workspace_diff",
    },
}
# The same for the operations of Studio.
_READING_OPERATIONS = {
    "browser.settings",
    "computer.settings",
    "creatures.call",
    "files.browse",
    "files.creature_find",
    "files.creature_part",
    "files.creature_text",
    "files.find",
    "files.part",
    "files.read",
    "files.session_part",
    "files.space",
    "files.tree",
    "gems.diary",
    "gems.list",
    "gems.month",
    "gems.options",
    "gems.results",
    "gems.show",
    "gems.work",
    "memory.read",
    "node.metrics",
    "rooms.decisions",
    "rooms.find",
    "rooms.states",
    "sessions.at_work",
    "sessions.bridges",
    "sessions.conversation_id",
    "sessions.get",
    "sessions.history_detail",
    "sessions.history_index",
    "sessions.history_page",
    "sessions.last_event",
    "sessions.list",
    "sessions.live_facts",
    "sessions.path",
    "sessions.search_history",
    "sessions.search_status",
    "sessions.view",
    "symbionts.list",
    "symbionts.timeline",
}


def only_reads(namespace: str, type_: str, body: Mapping[str, Any] | None) -> bool:
    """Whether a request of the host leaves everything as it is."""
    type_ = unlimited_type(type_)
    if namespace == "terrarium.node" and type_ == "call":
        return (body or {}).get("name") in _READING_OPERATIONS
    return type_ in _READING.get(namespace, ())


def _works(creature: Any) -> bool:
    """Whether what is shown of a creature may go on changing by itself."""
    agent = creature.agent
    compaction = getattr(agent, "compact_manager", None)
    return (
        has_input(creature)
        or creature._turn_work_pending()
        or creature._background_work_pending()
        or bool(agent_live_job_ids(agent))
        or bool(getattr(compaction, "is_compacting", False))
    )


def _stamp(path: str) -> tuple[int, int] | None:
    try:
        stat = os.stat(path)
    except OSError:
        return None
    return stat.st_mtime_ns, stat.st_size


def _stamps(paths: Iterable[str]) -> dict[str, tuple[int, int] | None]:
    return {path: _stamp(path) for path in paths}


def _nothing() -> None:
    pass


class Stirring:
    """Knows whether anything may have changed since everything was read last.

    The engine tells its events and the link its requests (:meth:`heard`). ``count`` is
    another number after everything that may have changed something.
    """

    def __init__(self, engine: Terrarium) -> None:
        self._engine = engine
        self.count = 0
        # How many requests are worked on that may change something.
        self._open = 0
        # Set once something was heard, until the next look.
        self.news = asyncio.Event()
        self._heard_at = float("-inf")
        self._read_at = float("-inf")
        # What each guest of the engine was at the last look, and each file.
        self._guests: Any = None
        self._files: dict[str, tuple[int, int] | None] = {}
        self._take_up: dict[str, Callable[[], None]] = {}
        engine.on_event.append(self._event)
        # What the status of creatures reads: files, and folders of fetched programs.
        read = (computer.settings_path(), profiles_path())
        fetched = (browser.PROGRAM.folder, CONVERTER.folder)
        self.follow(dict.fromkeys((*read, *fetched), _nothing))

    def follow(self, files: Mapping[Path, Callable[[], None]]) -> None:
        """Look at ``files`` too, and call what stands beside one once that changed."""
        self._take_up |= {str(path): take_up for path, take_up in files.items()}
        self._files |= _stamps(map(str, files))

    def end(self) -> None:
        self._engine.on_event.remove(self._event)

    def _event(self, _event: EngineEvent) -> None:
        self.heard()

    def heard(self) -> None:
        """Something changes now, or did a moment ago."""
        self.noticed()
        self.news.set()

    def noticed(self) -> None:
        """The same, for what may come often: it waits for the next look."""
        self.count += 1
        self._heard_at = time.monotonic()

    @contextmanager
    def changing(self) -> Iterator[None]:
        """Inside the block something may change at any time."""
        self._open += 1
        try:
            yield
        finally:
            self._open -= 1
            self.noticed()

    @property
    def works(self) -> bool:
        """Whether a creature is at work, a session comes back or a request changes
        something."""
        engine = self._engine
        return bool(self._open or engine._restoring_stores) or any(
            map(_works, engine.list_creatures())
        )

    async def look(self) -> None:
        """Take up what nobody tells: other settings, and what goes on by itself."""
        self.news.clear()
        files = await asyncio.to_thread(_stamps, tuple(self._take_up))
        others = [path for path, stamp in files.items() if stamp != self._files[path]]
        self._files = files
        for path in others:
            try:
                self._take_up[path]()
            except Exception:
                logger.exception("a changed setting was not taken up")
        guests = [
            (creature.creature_id, creature.agent.presence())
            for creature in self._engine.list_creatures()
            if is_guest(creature.agent)
        ]
        if others or guests != self._guests or self.works:
            self._guests = guests
            self.noticed()
        elif time.monotonic() - self._heard_at < AFTER_SECONDS:
            self.count += 1

    @property
    def is_due(self) -> bool:
        """Whether everything was read so long ago that it is read untold."""
        return time.monotonic() - self._read_at >= SELDOM_SECONDS

    def reads(self) -> None:
        """Everything is read now."""
        self._read_at = time.monotonic()


__all__ = ["Stirring", "only_reads"]
