"""Have the settings for the whole KT hold on every machine of a laboratory.

They live in the files of the host: whether creatures ask before changes, how many
others they may start, when they read what is said in a channel, and which folders
are projects. Each worker is told them when it joins and when they change.
"""

import asyncio
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

import kohakuterrarium.builtins.plugins.permgate.asking as asking
from kohakuterrarium.errors import KTError
from kohakuterrarium.laboratory._internal.client import ServiceNotAvailableError
from kohakuterrarium.studio.node.attach.input_ops import answers_before
from kohakuterrarium.studio.persistence.projects.servers import saved_on
from kohakuterrarium.terrarium.attention.settings import (
    load_settings as load_attention,
)
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE
from kohakuterrarium.terrarium.multi_node.sending import Message
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.spawn.host_settings import HostSettings
from kohakuterrarium.terrarium.spawn.settings import load_settings
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

# How often the files are looked at, and how long a worker may take to answer.
LOOKS_EVERY = 1.0
TELL_SECONDS = 5.0
# The kinds of answers to a question, and where each says which button was pressed.
_BUTTON_IN = {"ui_reply": "action_id", "widget_msg": "name"}


class SettingsForAll:
    """The settings of one host. ``choice_file`` has what its user said about asking,
    ``projects_file`` the projects of the account."""

    def __init__(
        self,
        service: "MultiNodeTerrariumService",
        choice_file: Callable[[], Path],
        projects_file: Path,
    ) -> None:
        self._service = service
        self.choice_file = choice_file
        self._projects_file = projects_file
        # What each worker was told last; None for one that cannot take it.
        self._told: dict[str, HostSettings | None] = {}
        service.messages.on_arrived.append(self._heed_held)

    def _now(self, node: str) -> HostSettings:
        file = self.choice_file()
        return HostSettings(
            asking.is_off(file),
            load_settings(),
            asking.decision_in(file),
            load_attention(),
            self._projects(node),
            asking.reach_in(file) == asking.ALL,
        )

    def _projects(self, node: str) -> tuple[dict[str, Any], ...]:
        try:
            return tuple(saved_on(self._projects_file, node))
        except (KTError, OSError) as exc:
            logger.warning("the projects could not be read", error=str(exc))
            return told.projects if (told := self._told.get(node)) else ()

    async def tell(self, node: str) -> None:
        """Tell a worker that joined, before anything runs there."""
        self._told.pop(node, None)
        await self._tell(node, await asyncio.to_thread(self._now, node))

    async def follow(self, node: str) -> None:
        """Tell a worker every change; ends for one that cannot take them."""
        while node not in self._told or self._told[node] is not None:
            now = await asyncio.to_thread(self._now, node)
            if now != self._told.get(node):
                await self._tell(node, now)
            await asyncio.sleep(LOOKS_EVERY)

    async def bring_up_to_date(self, node: str) -> None:
        """Tell a worker now what changed since it was told last."""
        if (told := self._told.get(node)) is None:
            return
        now = await asyncio.to_thread(self._now, node)
        if now != told:
            await self._tell(node, now)

    async def _tell(self, node: str, now: HostSettings) -> None:
        body = {"settings": now.to_dict()}
        try:
            await self._service.node_call(
                "node.take_settings", body, node=node, timeout=TELL_SECONDS
            )
        except (NodeOperationError, ServiceNotAvailableError):
            logger.info("a worker keeps settings of its own", node=node)
            self._told[node] = None
        except Exception as exc:  # noqa: BLE001 - it is told again a little later
            logger.info("a worker was not told the settings", node=node, error=str(exc))
        else:
            self._told[node] = now

    def heed(self, node: str, answer: Mapping[str, Any]) -> None:
        """Take in the answer "never ask again" that the user gave a creature of ``node``."""
        button = _BUTTON_IN.get(str(answer.get("type")))
        if node in ("", HOST_NODE) or button is None:
            return
        question = str(answer.get("event_id"))
        if asking.is_never_again(question, answer.get(button)):
            asking.end_with(self.choice_file(), question)

    def _heed_held(self, message: Message) -> None:
        if message.kind == "input":
            for answer in answers_before(message.body["frame"]):
                self.heed(message.node, answer)


__all__ = ["LOOKS_EVERY", "SettingsForAll"]
