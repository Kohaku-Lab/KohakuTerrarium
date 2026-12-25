"""The bots of a Gems in chat apps: connect one, see how it stands, disconnect it."""

import asyncio
import re
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Card, Confirm, Picker, Prompt

from kohakuterrarium.studio.gems.words import linked, problem, refused
from kohakuterrarium.terminal.ktui.around.gems.places import look_after, place_text
from kohakuterrarium.terminal.ktui.around.kt import named
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.wording.language import system_language

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

CONNECT = "connect"
_LINK = re.compile(r"\]\((https://[^)\s]+)\)")
# while the code to write is shown, whether it was used is looked at this often (seconds)
LOOKS_EVERY = 2.0
NO_APP = "Install kt-biome to connect Discord, Telegram or QQ."
GROUP = "For a group: add {name} to it and write there once:"


def bots_text(chat: dict[str, Any]) -> str:
    """Its bots and how they stand, in one line."""
    titles = {app["name"]: app["title"] for app in chat["apps"]}
    return " · ".join(
        f"{titles.get(link['app'], link['app'])}: {linked(link['state'])}"
        for link in chat["links"]
    )


class Chat:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    async def open(self, name: str, at: str) -> None:
        """Its bots, their places, and a way to a new one; until it is closed."""
        kt = self.shell.kt
        while True:
            chat = await kt.get(at)
            links = {link["id"]: link for link in chat["links"]}
            if not links:
                await self._connect(chat["apps"], at)
                if not (await kt.get(at))["links"]:
                    return
                continue
            apps = {app["name"]: app for app in chat["apps"]}
            rows = [
                {
                    "label": link["name"],
                    "detail": _about(link, apps.get(link["app"])),
                    "value": link["id"],
                }
                for link in links.values()
            ]
            rows.append({"label": say("+ Connect another"), "value": CONNECT})
            title = f"{name} · {say('Chat apps')}"
            picked = await self.shell.panel(Picker(items=rows, title=title))
            if not picked:
                return
            if picked == CONNECT:
                await self._connect(chat["apps"], at)
            else:
                await self._bot(str(picked), at)

    # -- a new one --------------------------------------------------------

    async def _connect(self, apps: list[dict[str, Any]], at: str) -> None:
        shell = self.shell
        if not apps:
            close = [{"id": "close", "label": say("Close")}]
            body = f"{say(NO_APP)}\n\n`kt install @kt-biome`"
            await shell.panel(Card(title=say("Chat apps"), body=body, actions=close))
            return
        rows = [{"label": app["title"], "value": app["name"]} for app in apps]
        title = say("Connect a chat app")
        picked = await shell.panel(Picker(items=rows, title=title))
        app = next((one for one in apps if one["name"] == picked), None)
        if app is None or not await self._steps(app):
            return
        link = None
        while link is None:
            token = await self._token(
                app.get("token_parts") or [say("Token of the bot")]
            )
            if not token:
                return
            shell.app.notify(say("Connecting…"), "info")
            body = {"app": app["name"], "token": token, "language": system_language()}
            try:
                link = await shell.kt.post(f"{at}/links", body)
            except RemoteError as exc:
                if not await self._again(exc, app):
                    return
        await self._first_word(link, app, at)

    async def _again(self, error: RemoteError, app: dict[str, Any]) -> bool:
        """Why the bot could not be connected; whether the user has another token."""
        known = error.problem
        card = Card(
            title=say("Connect {app}", app=app["title"]),
            body=problem(known, app) if known else refused(error.detail),
            actions=[
                {"id": "again", "label": say("Try again")},
                {"id": "close", "label": say("Close")},
            ],
        )
        return await self.shell.panel(card) == "again"

    async def _steps(self, app: dict[str, Any]) -> bool:
        """What to do in the chat app to get a token; False when that was left."""
        steps = app.get("steps_i18n", {}).get(system_language()) or app["steps"]
        body = "\n".join(f"{number}. {step}" for number, step in enumerate(steps, 1))
        title = say("Connect {app}", app=app["title"])
        page = _LINK.search(body)
        actions = [
            {"id": "on", "label": say("I have it")},
            {"id": "close", "label": say("Later")},
        ]
        if page:
            actions.insert(0, {"id": "page", "label": say("Open the link")})
            body += f"\n\n{page[1]}"
        chosen = "page" if page else "on"
        while True:
            card = Card(title=title, body=body, actions=actions, default=chosen)
            if (picked := await self.shell.panel(card)) != "page":
                return picked == "on"
            self.shell.app.open_url(page[1])
            chosen = "on"

    async def _token(self, parts: list[str]) -> str:
        """The token by its parts; the last one is a secret. Empty when it was left."""
        said = []
        for part in parts:
            secret = part == parts[-1]
            answer = await self.shell.panel(Prompt(question=part, secret=secret))
            if answer is None:
                return ""
            said.append(str(answer).strip())
        return ":".join(filter(None, said))

    async def _first_word(
        self, link: dict[str, Any], app: dict[str, Any], at: str
    ) -> None:
        """Shows how to write to the bot first, until it was written to or closed."""
        shell = self.shell
        written = asyncio.create_task(self._written(link["id"], at))
        actions = []
        if link["invite_url"]:
            actions.append({"id": "invite", "label": say("Add to a server or group")})
        if pair := link["pair"]:
            actions.append({"id": "code", "label": say("Copy the code")})
            if pair["url"]:
                actions.append({"id": "url", "label": say("Open the link")})
        actions.append({"id": "close", "label": say("Close")})
        title = say("{name} is connected.", name=link["name"])
        try:
            while not written.done():
                card = Card(title=title, body=_how(link, app), actions=actions)
                panel = asyncio.create_task(shell.panel(card))
                await asyncio.wait(
                    {written, panel}, return_when=asyncio.FIRST_COMPLETED
                )
                if not panel.done():
                    panel.cancel()
                    await asyncio.wait({panel})
                    break
                match panel.result():
                    case "invite":
                        shell.app.open_url(link["invite_url"])
                    case "url":
                        shell.app.open_url(link["pair"]["url"])
                    case "code":
                        shell.app.copy(link["pair"]["code"])
                    case _:
                        return
            said = say("{name} got your first words.", name=link["name"])
            shell.app.notify(said, "success")
        finally:
            written.cancel()
            await asyncio.gather(written, return_exceptions=True)

    async def _written(self, link_id: str, at: str) -> None:
        """Returns once somebody wrote to the bot."""
        while True:
            for link in (await self.shell.kt.get(at))["links"]:
                if link["id"] == link_id and link["places"]:
                    return
            await asyncio.sleep(LOOKS_EVERY)

    # -- one that is there ------------------------------------------------

    async def _bot(self, link_id: str, at: str) -> None:
        """Its places, and what can be done with it, until it is closed."""
        shell, kt = self.shell, self.shell.kt
        here = f"{at}/links/{named(link_id)}"
        while True:
            chat = await kt.get(at)
            link = next((one for one in chat["links"] if one["id"] == link_id), None)
            if link is None:
                return
            app = next((a for a in chat["apps"] if a["name"] == link["app"]), None)
            rows = [
                {
                    "label": place["address"],
                    "detail": place_text(place, app),
                    "value": f"place:{place['id']}",
                }
                for place in link["places"]
            ]
            rows += _bot_rows(link)
            title = f"{link['name']} · {_about(link, app)}"
            picked = str(await shell.panel(Picker(items=rows, title=title)) or "")
            verb, _, place_id = picked.partition(":")
            match verb:
                case "place":
                    place = next(p for p in link["places"] if p["id"] == place_id)
                    await look_after(shell, place, f"{here}/places/{named(place_id)}")
                case "first":
                    await self._first_word(link, app or {"title": link["app"]}, at)
                case "check":
                    await kt.post(f"{here}/check")
                case "invite":
                    shell.app.open_url(link["invite_url"])
                case "remove":
                    question = say("Disconnect {name}?", name=link["name"])
                    if await shell.panel(Confirm(question=question)):
                        await kt.delete(here)
                case _:
                    return


def _bot_rows(link: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    if link["pair"] or not link["places"]:
        rows.append(("first", "How to write to it", ""))
    if link["invite_url"]:
        rows.append(("invite", "Add to a server or group", ""))
    if code := link.get("place_code"):
        rows.append(("first", "Have it in a group", f"@{link['name']} {code}"))
    if link["state"] != "connected":
        rows.append(("check", "Check again", ""))
    rows.append(("remove", "Disconnect", ""))
    return [
        {"value": value, "label": say(label), "detail": detail or None}
        for value, label, detail in rows
    ]


def _about(link: dict[str, Any], app: dict[str, Any] | None) -> str:
    said = [(app or {}).get("title") or link["app"], linked(link["state"])]
    said += [_plain(problem(one, app)) for one in link["problems"]]
    return " · ".join(said)


def _how(link: dict[str, Any], app: dict[str, Any]) -> str:
    """How the bot learns who its user is, and how it comes into a group."""
    name, lines = link["name"], []
    if pair := link["pair"]:
        lines.append(f"{say('Send this code to {name}:', name=name)} `{pair['code']}`")
        if pair["url"]:
            lines.append(f"{say('or open this link')}: {pair['url']}")
    else:
        write = (
            "Now write to it in {app}: a direct message, or @{name} in a channel or "
            "group."
        )
        lines.append(say(write, app=app["title"], name=name))
    if code := link.get("place_code"):
        lines.append(f"{say(GROUP, name=name)} `@{name} {code}`")
    lines += [f"! {_plain(problem(one, app))}" for one in link["problems"]]
    return "\n\n".join(lines)


def _plain(text: str) -> str:
    return text.replace("**", "")


__all__ = ["Chat", "bots_text"]
