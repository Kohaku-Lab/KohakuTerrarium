"""The model picker: presets at once, then each provider's own list as it arrives."""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Node, Picker

from kohakuterrarium.builtins.ktui.models.items import model_items, selector_of
from kohakuterrarium.builtins.ktui.models.offers import (
    AGAIN,
    OFFER,
    group_of,
    notice_item,
    offer_items,
    offer_selector,
    save_request,
    unread_item,
    with_lists,
)
from kohakuterrarium.builtins.ktui.models.sources import ModelSource, PresetsChanged

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

FILTER = "type to filter by provider or model"
NO_LIST = "this provider lists no models"


def _reason(exc: BaseException) -> str:
    return str(getattr(exc, "detail", "") or exc or type(exc).__name__)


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
            answer = await self._ask(again)
            value = answer.get("value") if isinstance(answer, dict) else answer
            value = str(value or "")
            if value.startswith(AGAIN):
                again = value.removeprefix(AGAIN)
                continue
            if not value.startswith(OFFER):
                return selector_of(answer)
            try:
                return await self._take(value.removeprefix(OFFER), answer)
            except PresetsChanged:
                self.shell.app.notify(
                    "the saved models changed meanwhile: choose again", "warning"
                )
                again = ""
            except Exception as exc:
                self.shell.app.notify(f"model not saved: {_reason(exc)}", "error")
                return ""

    async def _take(self, key: str, answer: Any) -> str:
        provider, row = key.partition("/")[0], self._rows[key]
        preset = save_request(row)
        if preset is not None:
            await self.source.save(preset)
        return offer_selector(provider, row, answer)

    async def _ask(self, again: str) -> Any:
        presets, providers = await asyncio.gather(
            self.source.presets(), self.source.providers(), return_exceptions=True
        )
        if isinstance(presets, BaseException):
            self.shell.app.notify(f"could not list models: {_reason(presets)}", "error")
            return None
        items = model_items(presets, self.current)
        if isinstance(providers, BaseException):
            items.append(unread_item(_reason(providers)))
            providers = []
        if not items and not providers:
            self.shell.app.notify("no models configured", "warning")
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
        reads = {
            asyncio.ensure_future(self._read(name, refresh=name == again)): name
            for name in names
        }
        waiting, stale = set(reads), []
        try:
            while waiting:
                done, waiting = await asyncio.wait(
                    waiting, return_when=asyncio.FIRST_COMPLETED
                )
                for task in done:
                    items, old = task.result()
                    node.append(items)
                    if old:
                        stale.append(reads[task])
                node.update(placeholder=_placeholder(len(waiting)))
            for name in stale:
                items, _ = await self._read(name, revalidate=True)
                if items:
                    node.append(items)
        finally:
            for task in reads:
                task.cancel()

    async def _read(self, name: str, **how: bool) -> tuple[list[dict[str, Any]], bool]:
        """The items of one provider that are not listed yet, and whether its list is old."""
        update = bool(how.get("revalidate"))
        try:
            body = await self.source.offered(name, **how) or {}
        except Exception as exc:
            return ([] if update else [notice_item(name, _reason(exc))]), False
        rows = [row for row in body.get("models") or [] if row.get("id")]
        known = self._rows if update else {}
        new = [row for row in rows if f"{name}/{row['id']}" not in known]
        self._rows.update({f"{name}/{row['id']}": row for row in rows})
        items = offer_items(name, new, self.current)
        if not rows and not update:
            items = [notice_item(name, NO_LIST)]
        return items, bool(body.get("stale"))


def _placeholder(reading: int) -> str:
    match reading:
        case 0:
            return FILTER
        case 1:
            return f"{FILTER} · reading 1 provider's list…"
        case _:
            return f"{FILTER} · reading {reading} providers' lists…"
