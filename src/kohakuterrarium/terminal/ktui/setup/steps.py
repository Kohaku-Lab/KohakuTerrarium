"""From a picked source to a model that answers, one dialog at a time."""

from dataclasses import replace
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Card, Picker, Prompt

from kohakuterrarium.llm.sign_in.browser import has_browser
from kohakuterrarium.studio.setup.connect.address import is_near
from kohakuterrarium.studio.setup.connect.choice import (
    INFORM,
    PAGES,
    changed,
    finishing,
    request_for,
)
from kohakuterrarium.studio.setup.connect.request import ConnectRequest
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.texts import text
from kohakuterrarium.terminal.ktui.format import literal
from kohakuterrarium.terminal.ktui.setup.attempt import AttemptCard
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.config_dir import config_path

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

DEMO = {"type": "demo"}
# Whose key page is named where a key is asked for; more do not fit one line.
_KEY_PAGES = ("openrouter", "openai")
_ADDRESS = "http://127.0.0.1:11434 · https://api.example.com/v1"


class Steps:
    """Every dialog closes with esc, which leads back to the list of sources."""

    def __init__(self, shell: "KtuiShell", flow: SetupFlow, lang: str) -> None:
        self._shell = shell
        self._flow = flow
        self._lang = lang

    async def connect(self, source: dict[str, Any]) -> dict[str, Any] | None:
        """The ``done`` event or ``DEMO``; None goes back to the list."""
        return await self._carry_out(await self._request(source))

    async def finish(self, row: dict[str, Any]) -> dict[str, Any] | None:
        """:meth:`connect` for a program that is being installed or not connected yet."""
        return await self._carry_out(finishing(row, same_computer=has_browser()))

    async def _carry_out(self, request: ConnectRequest | None) -> dict[str, Any] | None:
        while request is not None:
            attempt = self._flow.connect(request, self._lang)
            event = await AttemptCard(self._shell, attempt, self._lang).run()
            match event and event["type"]:
                case "done":
                    return event
                case "models":
                    model = await self._pick(event["title"]["text"], event["models"])
                    given = event.get("set")
                    request = (
                        changed(request, "choose_model", model, given)
                        if model
                        else None
                    )
                case "by_code":
                    request = replace(request, same_computer=False, way="")
                case "problem":
                    request = await self._after_problem(request, event["problem"])
                    if request is DEMO:
                        return DEMO
                case _:
                    return None
        return None

    async def _request(self, source: dict[str, Any]) -> ConnectRequest | None:
        match source["kind"]:
            case "key":
                key = await self._ask("ktui.key", secret=True, hint=self._where(source))
                return request_for(source, value=key) if key else None
            case "address":
                return await self._address(source)
            case _ if source["elsewhere"]:
                self._shell.app.notify(source["how"], "info", ttl=20)
                return None
            case "program" if not source["usable"]:
                return await self.what_first(source)
            case "grok":
                self._shell.app.notify(source["detail"]["text"], "info")
                return None
        return request_for(source, same_computer=has_browser())

    async def _address(self, source: dict[str, Any]) -> ConnectRequest | None:
        """The address, and for one outside this network its API and its key."""
        address = await self._ask("ktui.address", hint=_ADDRESS)
        if not address:
            return None
        api, key = "", ""
        if not is_near(address):
            apis = source["apis"]
            items = [
                {"label": option["title"], "value": option["id"] or "auto"}
                for option in apis["options"]
            ]
            picked = await self._shell.panel(
                Picker(items=items, title=apis["title"], esc=say("back"))
            )
            if not picked:
                return None
            api = "" if picked == "auto" else str(picked)
            question = text("ktui.key_optional", self._lang)
            typed = await self._shell.panel(
                Prompt(question=question, secret=True, esc=say("back"))
            )
            if typed is None:
                return None
            key = str(typed).strip()
        return request_for(source, value=address, key=key, api=api)

    async def what_first(self, source: dict[str, Any]) -> None:
        """What has to be done outside KT before the program can be used."""
        copy = {"id": "copy", "label": text("action.copy_command", self._lang)}
        back = {"id": "back", "label": text("ktui.back", self._lang)}
        title = source["title"]["text"]
        card = Card(title=title, body=source["how"], actions=[copy, back])
        if await self._shell.panel(card) == "copy":
            self._inform(source)

    def _where(self, source: dict[str, Any]) -> str:
        """The pages of the most used keys, for somebody who has none yet."""
        pages = [
            page["url"].split("://")[1]
            for name in _KEY_PAGES
            for page in source["pages"]
            if page["id"] == name
        ]
        return text("ktui.key_where", self._lang, pages=" · ".join(pages))

    async def _after_problem(
        self, request: ConnectRequest, problem: dict[str, Any]
    ) -> ConnectRequest | dict[str, Any] | None:
        name = await self.solve(problem)
        if name == "demo":
            return DEMO
        action = next((a for a in problem["actions"] if a["id"] == name), {})
        given = action.get("set")
        if name in ("retry", "new_code", "by_browser"):
            return changed(request, name, given=given)
        if name.startswith(("edit_", "choose_")):
            if value := await self._value(name, action, request):
                return changed(request, name, value, given)
            return await self._after_problem(request, problem)
        return None

    async def solve(self, problem: dict[str, Any]) -> str:
        """Show a problem; the id of the action that goes on, empty when it was closed.

        Actions that only tell or open something are carried out here.
        """
        said = [problem["cause"]["text"]]
        if answered := problem.get("said"):
            said.append(literal(answered["text"]))
        if problem["detail"]:
            said.append(
                text("cli.details", self._lang, text=literal(problem["detail"]))
            )
        actions = {action["id"]: action for action in problem["actions"]}
        while True:
            card = Card(
                title=problem["title"]["text"],
                body="\n\n".join(said),
                actions=[
                    {"id": name, "label": action["label"]}
                    for name, action in actions.items()
                ],
            )
            name = str(await self._shell.panel(card) or "")
            if name in PAGES:
                said.append(actions[name]["url"])
                if has_browser():
                    self._shell.app.open_url(actions[name]["url"])
            elif name in INFORM:
                said.append(self._inform(actions[name]))
            elif name == "open_settings_file":
                file = problem["title"]["values"]["file"]
                said.append(literal(config_path() / file))
            else:
                return name

    def _inform(self, action: dict[str, Any]) -> str:
        if command := action.get("command"):
            self._shell.app.copy(command)
            self._shell.app.notify(text("ktui.command_copied", self._lang), "success")
            return f"`{command}`"
        return action["text"]

    async def _value(
        self, name: str, action: dict[str, Any], request: ConnectRequest
    ) -> str:
        match name:
            case "edit_key":
                return await self._ask("ktui.key", secret=True)
            case "edit_address":
                return await self._ask(
                    "ktui.address", value=request.base_url, hint=_ADDRESS
                )
            case "choose_provider":
                items = [(p["name"], p["id"]) for p in action["providers"]]
                return await self._pick(action["label"], items)
        if models := action.get("models"):
            return await self._pick(action["label"], models)
        return await self._ask("cli.model")

    async def _ask(
        self, key: str, *, secret: bool = False, value: str = "", hint: str = ""
    ) -> str:
        answer = await self._shell.panel(
            Prompt(
                question=text(key, self._lang),
                secret=secret or None,
                value=value or None,
                marked=True,
                placeholder=hint or None,
                esc=say("back"),
            )
        )
        return str(answer or "").strip()

    async def _pick(self, title: str, rows: list[str] | list[tuple[str, str]]) -> str:
        pairs = [row if isinstance(row, tuple) else (row, row) for row in rows]
        items = [{"label": label, "value": value} for label, value in pairs]
        picker = Picker(items=items, title=title, esc=say("back"))
        return str(await self._shell.panel(picker) or "")


__all__ = ["DEMO", "Steps"]
