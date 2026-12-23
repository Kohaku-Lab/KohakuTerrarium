"""From a picked source to a model that answers, one dialog at a time."""

from typing import TYPE_CHECKING, Any

from kohakutui.ui import Card, Picker, Prompt

from kohakuterrarium.builtins.ktui.setup.attempt import AttemptCard
from kohakuterrarium.cli.setup.attempt import has_browser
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

_HIDDEN = ("demo",)


class Steps:
    """Every dialog closes with esc, which leads back to the list of sources."""

    def __init__(self, shell: "KtuiShell", flow: SetupFlow, lang: str) -> None:
        self._shell = shell
        self._flow = flow
        self._lang = lang

    async def connect(self, source: dict[str, Any]) -> dict[str, Any] | None:
        """The ``done`` event, or None to go back to the list."""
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
                case "problem":
                    request = await self._after_problem(request, event["problem"])
                case _:
                    return None
        return None

    async def _request(self, source: dict[str, Any]) -> ConnectRequest | None:
        detail = source["detail"]["text"]
        match source["kind"]:
            case "key":
                key = await self._ask("ktui.key", secret=True)
                return request_for(source, value=key) if key else None
            case "address":
                address = await self._ask("ktui.address")
                return request_for(source, value=address) if address else None
            case "grok":
                self._shell.app.notify(detail, "info")
                return None
            case "program":
                if not source["usable"]:
                    self._shell.app.notify(detail, "info")
                    return None
                body = f"{detail}\n\n{source['terms']}"
                agreed = await self._agree(source["title"]["text"], body, source)
                return request_for(source) if agreed else None
        if source["needs_consent"]:
            consent = source["consent"]
            if not await self._agree(consent["question"], consent["detail"], source):
                return None
        return request_for(source, same_computer=has_browser())

    async def _agree(self, title: str, body: str, source: dict[str, Any]) -> bool:
        """Ask for consent; the declining answer is the highlighted one."""
        yes = source.get("button") or source["consent"]["yes"]
        no = {"id": "no", "label": text("consent.no", self._lang)}
        card = Card(
            title=title,
            body=body,
            actions=[no, {"id": "yes", "label": yes}],
            default="no",
        )
        return await self._shell.panel(card) == "yes"

    async def _after_problem(
        self, request: ConnectRequest, problem: dict[str, Any]
    ) -> ConnectRequest | None:
        said = [problem["cause"]["text"]]
        if problem["detail"]:
            said.append(text("cli.details", self._lang, text=problem["detail"]))
        actions = {a["id"]: a for a in problem["actions"] if a["id"] not in _HIDDEN}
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
            if name in PAGES:
                said.append(actions[name]["url"])
                if has_browser():
                    self._shell.app.open_url(actions[name]["url"])
            elif name in INFORM:
                said.append(self._inform(actions[name]))
            elif name == "open_settings_file":
                file = problem["title"]["values"]["file"]
                said.append(str(config_path() / file))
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


__all__ = ["Steps"]
