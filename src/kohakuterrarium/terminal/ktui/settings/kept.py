"""The settings of the whole KT that ktui shows, read and saved where the session runs: in
its server, or on this computer.
"""

import json
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from kohakuterrarium.core.given.played.converter.here import CONVERTER
from kohakuterrarium.llm.codex.image.budget import (
    CODEX_MAX_IMAGES,
    global_image_count,
    save_image_count,
)
from kohakuterrarium.llm.pictures.choice import (
    get_last_pictures,
    get_picture_model,
    usual,
)
from kohakuterrarium.llm.profiles.compaction.idle import (
    DEFAULT_TOKENS,
    get_compact_when_idle,
    set_compact_when_idle,
)
from kohakuterrarium.studio.identity import node_settings as node
from kohakuterrarium.studio.identity import session_summary
from kohakuterrarium.studio.identity.downloads import load_downloads, save_downloads
from kohakuterrarium.studio.identity.llm.pictures import (
    change_settings as change_pictures,
)
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.terrarium.attention import settings as attention
from kohakuterrarium.terrarium.spawn import settings as spawn
from kohakuterrarium.utils import log_files
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.host_api import is_loopback
from kohakuterrarium.utils.switches import SUMMARY_SOURCE

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

Values = dict[str, Any]

ASKING = "asking"
SPAWNING = "spawning"
ATTENTION = "attention"
SUMMARIES = "summaries"
PICTURES = "pictures"
PROCESS = "process"
LOGS = "logs"
DOWNLOADS = "downloads"
IDLE = "idle"
DRAWING = "drawing"
MEDIA = "media"

_IMAGE_FILE = "/api/settings/config-files/image-context/content"


@dataclass(frozen=True)
class _Group:
    """``load`` and ``save`` are for this computer, ``get`` and ``put`` for a server."""

    load: Callable[[], Values]
    save: Callable[[Values], Any]
    get: Callable[[Any], Awaitable[Values]]
    put: Callable[[Any, Values], Awaitable[Any]]


def _route(name: str) -> dict[str, Any]:
    path = f"/api/settings/{name}"
    return {
        "get": lambda server: server.get(path),
        "put": lambda server, values: server.put(path, values),
    }


def _choice(values: Values) -> str:
    return "ask" if values["ask"] else "free"


async def _get_asking(server: Any) -> Values:
    told = await server.get("/api/setup")
    return {"ask": told["defaults"]["approvals"] == "ask"}


async def _put_asking(server: Any, values: Values) -> None:
    await server.post("/api/setup/approvals", {"choice": _choice(values)})


async def _get_pictures(server: Any) -> Values:
    text = (await server.get(_IMAGE_FILE))["content"]
    return {"count": json.loads(text)["count"] if text else CODEX_MAX_IMAGES}


async def _put_pictures(server: Any, values: Values) -> None:
    await server.put(_IMAGE_FILE, {"content": json.dumps(values)})


_GROUPS = {
    ASKING: _Group(
        lambda: {"ask": approvals.asks()},
        lambda values: SetupFlow().choose_approvals(_choice(values)),
        _get_asking,
        _put_asking,
    ),
    SPAWNING: _Group(
        lambda: asdict(spawn.load_settings()), spawn.save_settings, **_route("spawn")
    ),
    ATTENTION: _Group(
        lambda: asdict(attention.load_settings()),
        attention.save_settings,
        **_route("attention"),
    ),
    SUMMARIES: _Group(
        lambda: {
            **asdict(session_summary.load_settings(apply_env=False)),
            "source_override": SUMMARY_SOURCE.read(),
        },
        session_summary.save_settings,
        **_route("session-summary"),
    ),
    PICTURES: _Group(
        lambda: {"count": global_image_count()},
        lambda values: save_image_count(values["count"]),
        _get_pictures,
        _put_pictures,
    ),
    PROCESS: _Group(
        lambda: {
            **asdict(node.load_settings()),
            "can_separate": node.can_separate(),
            "from_environment": node.process_from_environment(),
        },
        node.save_settings,
        **_route("node"),
    ),
    LOGS: _Group(
        lambda: asdict(log_files.load_settings()),
        log_files.save_settings,
        **_route("logs"),
    ),
    DOWNLOADS: _Group(load_downloads, save_downloads, **_route("downloads")),
    IDLE: _Group(
        lambda: {"tokens": get_compact_when_idle(), "default": DEFAULT_TOKENS},
        lambda values: set_compact_when_idle(values["tokens"]),
        **_route("compact-idle"),
    ),
    DRAWING: _Group(
        lambda: {
            "model": get_picture_model(),
            "last_pictures": get_last_pictures(),
            "usual": usual(),
        },
        change_pictures,
        **_route("pictures"),
    ),
    # Changed by ``converter.py``: it is downloaded or deleted, not set.
    MEDIA: _Group(
        lambda: asdict(CONVERTER.state()), lambda values: None, **_route("media")
    ),
}


class Kept:
    def __init__(self, shell: "KtuiShell"):
        self._shell = shell
        # what the server said, by group
        self._told: dict[str, Values] = {}

    @property
    def _server(self) -> Any:
        engine = self._shell.engine
        return engine.session if getattr(engine, "keeps_running", False) else None

    @property
    def elsewhere(self) -> bool:
        """The session runs in the KT of another computer."""
        server = self._server
        if server is None:
            return False
        return not is_loopback(urlsplit(server.base_url).hostname or "")

    def now(self, name: str) -> Values:
        """The values of a group; empty for a server that has not said them."""
        return self._told.get(name, {}) if self._server else _GROUPS[name].load()

    async def load(self) -> None:
        """Asks the server for every group; one it does not have is left out."""
        for name in _GROUPS if self._server else ():
            await self._ask(name)

    async def save(self, name: str, values: Values) -> Values:
        """Changes the values given; all of the group as they are now."""
        server = self._server
        if server is None:
            _GROUPS[name].save(values)
        else:
            await _GROUPS[name].put(server, values)
            await self._ask(name)
        return self.now(name)

    async def _ask(self, name: str) -> None:
        try:
            self._told[name] = await _GROUPS[name].get(self._server)
        except Exception as exc:
            logger.debug("setting not read", setting=name, error=str(exc))
            self._told.pop(name, None)
