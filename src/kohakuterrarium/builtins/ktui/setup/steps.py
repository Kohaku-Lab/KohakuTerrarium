"""From a picked source to a model that answers, one dialog at a time."""

from dataclasses import replace
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Card, Picker, Prompt

from kohakuterrarium.builtins.ktui.format import literal
from kohakuterrarium.builtins.ktui.setup.attempt import AttemptCard
from kohakuterrarium.llm.sign_in.browser import has_browser
from kohakuterrarium.studio.setup.connect.choice import (
    INFORM,
    PAGES,
    changed,
    request_for,
)
from kohakuterrarium.studio.setup.connect.request import ConnectRequest
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.texts import text
from kohakuterrarium.utils.config_dir import config_path

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

DEMO = {"type": "demo"}


class Steps:
    """Every dialog closes with esc, which leads back to the list of sources."""

    def __init__(self, shell: "KtuiShell", flow: SetupFlow, lang: str) -> None:
        self._shell = shell
        self._flow = flow
        self._lang = lang

    async def connect(self, source: dict[str, Any]) -> dict[str, Any] | None:
        """The ``done`` event or ``DEMO``; None goes back to the list."""
        request = await self._request(source)
        while request is not None:
            attempt = self._flow.connect(request, self._lang)
            event = await AttemptCard(self._shell, attempt, self._lang).run()
            match event and event["type"]:
                case "done":
                    return event
                case "models":
                    model = await self._pick(event["title"]["text"], event["models"])
                    request = changed(request, "choose_model", model) if model else None
                case "by_code":
                    request = replace(request, same_computer=False)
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
                key = await self._ask("ktui.key", secret=True)
                return request_for(source, value=key) if key else None
            case "address":
                address = await self._ask("ktui.address")
                return request_for(source, value=address) if address else None
        if source["kind"] == "grok" or source.get("usable") is False:
            self._shell.app.notify(source["detail"]["text"], "info")
            return None
        return request_for(source, same_computer=has_browser())

    async def _after_problem(
        self, request: ConnectRequest, problem: dict[str, Any]
    ) -> ConnectRequest | dict[str, Any] | None:
        said = [problem["cause"]["text"]]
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
            if name in ("retry", "new_code"):
                return request
            if name == "demo":
                return DEMO
            if name in PAGES:
                said.append(actions[name]["url"])
                if has_browser():
                    self._shell.app.open_url(actions[name]["url"])
            elif name in INFORM:
                said.append(self._inform(actions[name]))
            elif name == "open_settings_file":
                file = problem["title"]["values"]["file"]
                said.append(literal(config_path() / file))
            elif name.startswith(("edit_", "choose_")):
                if value := await self._value(name, actions[name], request):
                    return changed(request, name, value)
            else:
                return None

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
                return await self._ask("ktui.address", value=request.base_url)
            case "choose_provider":
                items = [(p["name"], p["id"]) for p in action["providers"]]
                return await self._pick(action["label"], items)
        if models := action.get("models"):
            return await self._pick(action["label"], models)
        return await self._ask("cli.model")

    async def _ask(self, key: str, *, secret: bool = False, value: str = "") -> str:
        question = text(key, self._lang)
        answer = await self._shell.panel(
            Prompt(question=question, secret=secret or None, value=value or None)
        )
        return str(answer or "").strip()

    async def _pick(self, title: str, rows: list[str] | list[tuple[str, str]]) -> str:
        pairs = [row if isinstance(row, tuple) else (row, row) for row in rows]
        items = [{"label": label, "value": value} for label, value in pairs]
        return str(await self._shell.panel(Picker(items=items, title=title)) or "")


__all__ = ["DEMO", "Steps"]
