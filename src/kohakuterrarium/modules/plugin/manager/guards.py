"""Guards that cannot check: what they refuse meanwhile, and when they work again."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from kohakuterrarium.errors import GuardFailedError, PluginBlockError
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.packages.installed.other_version import for_other_version
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How often a guard that failed is asked again by itself.
AGAIN_SECONDS = 5.0

Again = Callable[[], Any]


@dataclass
class _Broken:
    """A guard that failed; ``again`` repeats the last failed check of each tool."""

    plugin: BasePlugin
    error: str
    within: str = ""
    refused: bool = False
    again: dict[str, Again | None] = field(default_factory=dict)


class BrokenGuards:
    """The guards of one creature that failed, until they work again or are off.

    ``on_broken`` hears of the first call that one refuses, with the plugin, the error
    and the tool; ``on_over`` of one that no longer does, with whether it was switched off.
    """

    def __init__(self) -> None:
        self.on_broken: Callable[[BasePlugin, str, str], None] | None = None
        self.on_over: Callable[[str, bool], None] | None = None
        self._broken: dict[str, _Broken] = {}
        self._watch: asyncio.Task | None = None
        self._outer: tuple["BrokenGuards", str] | None = None

    def belong_to(self, outer: "BrokenGuards", within: str) -> None:
        """Tell those of the creature too, for its sub-agent ``within``."""
        self._outer = outer, within

    def report(
        self,
        plugin: BasePlugin,
        error: Exception,
        tool: str = "",
        again: Again | None = None,
        within: str = "",
    ) -> GuardFailedError:
        """Keep that ``plugin`` failed with ``error``; returns what refuses the call.

        ``again`` is the same check once more, and raises while it fails.
        """
        older = for_other_version(error)
        said = older or str(error) or type(error).__name__
        if self._outer is not None:
            outer, name = self._outer
            return outer.report(plugin, error, tool, again, name)
        key = _key(plugin.name, within)
        known = self._broken.get(key)
        if known is None:
            logger.warning(
                "Guard failed",
                plugin_name=plugin.name,
                error=said,
                exc_info=None if older else error,
            )
            known = self._broken[key] = _Broken(plugin, said, within)
        if tool and not known.refused:
            known.refused = True
            if self.on_broken is not None:
                self.on_broken(plugin, said, tool)
        known.plugin, known.error = plugin, said
        known.again[tool] = again
        self.watch()
        return GuardFailedError(plugin.name, said)

    def look_at(self, plugin: BasePlugin) -> None:
        """Keep a plugin that cannot check anything, before its first call."""
        if plugin.fault is not None:
            self.report(plugin, plugin.fault, again=partial(_no_fault, plugin))

    def worked(self, plugin: BasePlugin, tool: str) -> None:
        """A check of ``tool`` by ``plugin`` came to an end."""
        if self._outer is not None:
            outer, within = self._outer
            outer._passed(_key(plugin.name, within), tool)
        elif self._broken:
            self._passed(_key(plugin.name), tool)

    def _passed(self, key: str, tool: str) -> None:
        known = self._broken.get(key)
        if known is None or tool not in known.again:
            return
        del known.again[tool]
        if not known.again:
            self._over(key, off=False)

    def forget(self, name: str) -> None:
        """The plugin ``name`` checks nothing any more."""
        self._over(_key(name), off=True)

    def leave(self) -> None:
        """The sub-agent of these guards has ended."""
        if self._outer is not None:
            outer, within = self._outer
            for key in [key for key in outer._broken if key.startswith(f"{within}/")]:
                del outer._broken[key]
        if self._watch is not None:
            self._watch.cancel()
            self._watch = None

    def _over(self, key: str, *, off: bool) -> None:
        known = self._broken.pop(key, None)
        if known is not None and known.refused and self.on_over is not None:
            self.on_over(known.plugin.name, off)

    def standing(self) -> list[dict[str, Any]]:
        """Those that fail now: ``plugin``, ``error``, ``locked`` when it cannot be
        switched off, and the sub-agent it is ``within``."""
        return [
            {
                "plugin": one.plugin.name,
                "error": one.error,
                "locked": one.plugin.refuses_disable(),
                "within": one.within,
            }
            for one in list(self._broken.values())
        ]

    def watch(self) -> None:
        """Ask the failed ones again from time to time, where a loop runs."""
        if not self._broken or (self._watch is not None and not self._watch.done()):
            return
        try:
            self._watch = asyncio.get_running_loop().create_task(self._ask_again())
        except RuntimeError:
            return

    async def _ask_again(self) -> None:
        while self._broken:
            await asyncio.sleep(AGAIN_SECONDS)
            await self.check_again()

    async def check_again(self) -> None:
        """Repeat every failed check; a guard that comes through all of them works."""
        for key, known in list(self._broken.items()):
            for tool, again in list(known.again.items()):
                if again is not None and await _comes_through(again):
                    self._passed(key, tool)


def _no_fault(plugin: BasePlugin) -> None:
    if plugin.fault is not None:
        raise plugin.fault


def _key(plugin: str, within: str = "") -> str:
    return f"{within}/{plugin}"


async def _comes_through(again: Callable[[], Any | Awaitable[Any]]) -> bool:
    try:
        answer = again()
        if isinstance(answer, Awaitable):
            await answer
    except GuardFailedError:
        return False
    except PluginBlockError:
        return True
    except Exception:  # noqa: BLE001 - it fails as before
        return False
    return True


__all__ = ["BrokenGuards"]
