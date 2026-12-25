"""The model picker: presets at once, then each provider's own list as it arrives."""

import asyncio
from contextlib import aclosing
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Node, Picker

from kohakuterrarium.terminal.ktui.models.items import model_items, selector_of
from kohakuterrarium.terminal.ktui.models.lists import (
    ProviderList,
    read_lists,
    reason,
)
from kohakuterrarium.terminal.ktui.models.offers import (
    AGAIN,
    OFFER,
    group_of,
    notice_item,
    offer_items,
    unread_item,
    with_lists,
)
from kohakuterrarium.terminal.ktui.models.sources import (
    CHANGED,
    ModelSource,
    PresetsChanged,
    take,
)
from kohakuterrarium.terminal.ktui.words import many, say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell


class ModelPicker:
    """Asks for one model. A model only its provider lists is saved as a preset first."""

    def __init__(
        self, shell: "KtuiShell", source: ModelSource, title: str, current: str
    ):
        self.shell = shell
        self.source = source
        self.title = title
        self.current = current
        self._rows: dict[str, dict[str, Any]] = {}

    async def choose(self) -> str:
        """The chosen ``provider/name@…`` id, or ``""``."""
        again = ""
        while True:
            self._rows = {}
            answer = await self._ask(again)
            value = answer.get("value") if isinstance(answer, dict) else answer
            value = str(value or "")
            if value.startswith(AGAIN):
                again = value.removeprefix(AGAIN)
                continue
            if not value.startswith(OFFER):
                return selector_of(answer)
            key = value.removeprefix(OFFER)
            provider = key.partition("/")[0]
            try:
                return await take(self.source, provider, self._rows[key], answer)
            except PresetsChanged:
                self.shell.app.notify(say(CHANGED), "warning")
                again = ""
            except Exception as exc:
                self.shell.app.notify(
                    say("model not saved: {why}", why=reason(exc)), "error"
                )
                return ""

    async def _ask(self, again: str) -> Any:
        presets, providers = await asyncio.gather(
            self.source.presets(), self.source.providers(), return_exceptions=True
        )
        if isinstance(presets, BaseException):
            self.shell.app.notify(
                say("could not list models: {why}", why=reason(presets)), "error"
            )
            return None
        items = model_items(presets, self.current)
        if isinstance(providers, BaseException):
            items.append(unread_item(reason(providers)))
            providers = []
        if not items and not providers:
            self.shell.app.notify(say("no models configured"), "warning")
            return None
        names = [str(b["name"]) for b in providers]
        spec = Picker(
            items=with_lists(items, names),
            title=self.title,
            placeholder=_placeholder(len(providers)),
            max_visible=10,
            sidebar=True,
            section=group_of(again) if again in names else None,
        )
        filling: list[asyncio.Task] = []

        def opened(node: Node) -> None:
            filling.append(asyncio.ensure_future(self._fill(node, names, again)))

        try:
            return await self.shell.panel(spec, on_open=opened)
        finally:
            for task in filling:
                task.cancel()

    async def _fill(self, node: Node, names: list[str], again: str) -> None:
        """Adds each provider's list to its group, so nothing on screen moves."""
        async with aclosing(read_lists(self.source, names, again)) as reading:
            async for got in reading:
                node.append(self._new_items(got))
                node.update(placeholder=_placeholder(got.left))

    def _new_items(self, got: ProviderList) -> list[dict[str, Any]]:
        """What of ``got`` is not shown yet."""
        if got.why:
            return [notice_item(got.name, got.why)]
        rows = {f"{got.name}/{row['id']}": row for row in got.rows or []}
        new = [row for key, row in rows.items() if key not in self._rows]
        self._rows.update(rows)
        return offer_items(got.name, new, self.current)


def _placeholder(reading: int) -> str:
    if not reading:
        return say("type to filter by provider or model")
    return many(
        reading,
        "type to filter by provider or model · reading {n} provider's list…",
        "type to filter by provider or model · reading {n} providers' lists…",
    )
