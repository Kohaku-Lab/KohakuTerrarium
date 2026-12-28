"""The keys of one provider in ktui: add, rename, change, remove, which goes first, and
whether KT goes on with the next one."""

from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker, Prompt

from kohakuterrarium.builtins.user_commands.models.keys import STATES, name_of
from kohakuterrarium.studio.identity.api_keys import (
    add_key,
    change_keys,
    list_keys_payload,
    remove_key,
)
from kohakuterrarium.terminal.ktui.settings.look import tell_look
from kohakuterrarium.terminal.ktui.words import reason_of, say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

_ADD, _ROTATE = "add:", "rotate:"


def _of(provider: str) -> dict[str, Any]:
    rows = (row for row in list_keys_payload() if row["provider"] == provider)
    return next(rows, {"keys": [], "rotate": True})


def _detail(key: dict[str, Any]) -> str:
    """The end of a key and how it is."""
    state = say("in use") if key["used"] else ""
    if key["state"] is not None:
        state = say(STATES[key["state"]["kind"]])
    return " · ".join(filter(None, (key["masked"], state)))


class ProviderKeyList:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    async def open(self, provider: str) -> None:
        """The list, again after each change, until it is left."""
        while True:
            found = _of(provider)
            items = [
                {"label": name_of(say, key["name"]), "detail": _detail(key)}
                | {"value": key["id"]}
                for key in found["keys"]
            ]
            items.append(
                {"label": say("+ add a key"), "value": _ADD, "tone": "info"},
            )
            if len(found["keys"]) > 1:
                items.append(
                    {
                        "label": say("Go on with the next key when one is refused"),
                        "detail": say("on") if found["rotate"] else say("off"),
                        "value": _ROTATE,
                    }
                )
            title = say("Keys of {name}, in their order", name=provider)
            picked = await self.shell.panel(Picker(items=items, title=title))
            if not picked:
                return
            try:
                await self._act(provider, found, str(picked))
            except (LookupError, ValueError) as exc:
                self.shell.app.notify(
                    say("key not saved: {why}", why=reason_of(exc)), "error"
                )

    async def _act(self, provider: str, found: dict[str, Any], picked: str) -> None:
        if picked == _ADD:
            await self._add(provider, len(found["keys"]) + 1)
        elif picked == _ROTATE:
            change_keys(provider, rotate=not found["rotate"])
        else:
            key = next(one for one in found["keys"] if one["id"] == picked)
            await self._one(provider, key)

    async def _add(self, provider: str, number: int) -> None:
        secret = await self._ask(say("API key for {provider}", provider=provider), True)
        if not secret:
            return
        usual = say("Key {n}", n=number)
        name = await self._ask(say("Its name (empty: {name})", name=usual))
        if name is None:
            return
        add_key(provider, secret, name or usual)
        self.shell.app.notify(
            say("{provider}: key saved", provider=provider), "success"
        )
        self.shell.spawn(tell_look(self.shell, provider))

    async def _one(self, provider: str, key: dict[str, Any]) -> None:
        given = key["source"] == "env"
        actions = [("first", say("use it first"))]
        if not given:
            actions += [("name", say("rename")), ("key", say("change the key"))]
        actions.append(("remove", say("do not use it") if given else say("remove")))
        items = [{"label": label, "value": value} for value, label in actions]
        title = name_of(say, key["name"])
        match await self.shell.panel(Picker(items=items, title=title)):
            case "first":
                change_keys(provider, order=[key["id"]])
            case "name":
                if name := await self._ask(say("Its new name")):
                    change_keys(provider, key_id=key["id"], name=name)
            case "key":
                question = say("API key for {provider}", provider=provider)
                if secret := await self._ask(question, True):
                    change_keys(provider, key_id=key["id"], key=secret)
            case "remove":
                remove_key(provider, key["id"])

    async def _ask(self, question: str, secret: bool = False) -> str | None:
        """What was typed; None when the question was left."""
        placeholder = say("paste the key") if secret else ""
        asked = Prompt(question=question, placeholder=placeholder, secret=secret)
        typed = await self.shell.panel(asked)
        return None if typed is None else str(typed).strip()


__all__ = ["ProviderKeyList"]
