"""The questions of ``kt setup``, one numbered list at a time."""

import asyncio
import webbrowser
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.cli.setup.attempt import has_browser, print_problem, run_attempt
from kohakuterrarium.cli.setup.prompts import Prompts
from kohakuterrarium.studio.setup.connect.request import ConnectRequest
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.utils.config_dir import config_path

_INFORM = ("set_proxy", "certificate", "pull_model", "copy_command")
_PAGES = ("key_page", "billing_page")
_HIDDEN = ("demo",)


class Dialog:
    """Leads from nothing to a connected model and a first creature."""

    def __init__(self, flow: SetupFlow, prompts: Prompts, lang: str) -> None:
        self._flow = flow
        self._prompts = prompts
        self._lang = lang

    def connect(self) -> dict[str, Any]:
        """Ask until something answers; returns the ``done`` event."""
        while True:
            request = self._choose_source()
            while request is not None:
                event = self._attempt(request)
                match event["type"]:
                    case "done":
                        self._prompts.say(event["text"]["text"])
                        return event
                    case "models":
                        models = event["models"]
                        picked = self._prompts.pick(event["title"]["text"], models)
                        request = replace(request, model=models[picked])
                    case _:
                        request = self._after_problem(request, event["problem"])

    def choose_creature(self) -> str:
        """Ask how to begin and return the creature to start with."""
        view = asyncio.run(self._flow.view(self._lang))
        start = view["start"]
        options = [
            f"{option['title']['text']}\n     {option['detail']['text']}"
            for option in start["options"]
        ]
        self._prompts.say()
        picked = start["options"][self._prompts.pick(start["title"]["text"], options)][
            "id"
        ]
        if picked == "ready" and not start["available"]:
            self._prompts.say(
                self._prompts.text("cli.installing", package=start["package"])
            )
        return asyncio.run(self._flow.choose_start(picked))

    def _choose_source(self) -> ConnectRequest | None:
        view = asyncio.run(self._flow.view(self._lang, here=Path.cwd(), search=True))
        texts = view["texts"]
        say = self._prompts.say
        say()
        say(texts["title"]["text"])
        say(texts["intro"]["text"])
        sources = [*view["found"], *view["other"]]
        for number, source in enumerate(sources, start=1):
            if number == 1 or number == len(view["found"]) + 1:
                say()
                say(texts["found" if number <= len(view["found"]) else "other"]["text"])
            say(f"  {number}. {source['title']['text']}")
            say(f"     {source['detail']['text']}")
        say()
        return self._request(sources[self._prompts.choose(sources)])

    def _request(self, source: dict[str, Any]) -> ConnectRequest | None:
        """What to send for a picked source; None goes back to the list."""
        prompts = self._prompts
        match source["kind"]:
            case "key":
                key = prompts.secret(prompts.text("cli.key"))
                return ConnectRequest("key", key=key) if key else None
            case "address":
                address = prompts.line(prompts.text("cli.address"))
                return ConnectRequest("server", base_url=address)
            case "server":
                return ConnectRequest(
                    "server", source["provider"], base_url=source["base_url"]
                )
            case "grok":
                prompts.say(source["detail"]["text"])
                return None
            case "program":
                prompts.say(source["detail"]["text"])
                if not source["usable"]:
                    return None
                prompts.say(source["terms"])
                if not prompts.yes(f"{source['button']}?", default=False):
                    return None
                return ConnectRequest("program", source["provider"], consent=True)
        if source["needs_consent"]:
            consent = source["consent"]
            prompts.say(consent["detail"])
            if not prompts.yes(consent["question"]):
                return None
        return ConnectRequest(
            source["kind"],
            source["provider"],
            consent=True,
            same_computer=has_browser(),
        )

    def _attempt(self, request: ConnectRequest) -> dict[str, Any]:
        self._prompts.say()
        return run_attempt(self._flow, request, self._prompts, self._lang)

    def _after_problem(
        self, request: ConnectRequest, problem: dict[str, Any]
    ) -> ConnectRequest | None:
        """Carry out an action; None goes back to the list of sources."""
        prompts = self._prompts
        print_problem(prompts, problem)
        actions = [a for a in problem["actions"] if a["id"] not in _HIDDEN]
        while True:
            labels = [action["label"] for action in actions]
            prompts.say()
            action = actions[prompts.pick(prompts.text("cli.or_choose"), labels)]
            match action["id"]:
                case "retry" | "new_code":
                    return request
                case "edit_key":
                    key = prompts.secret(prompts.text("cli.key"))
                    kind = "server" if request.kind == "server" else "key"
                    return replace(request, kind=kind, key=key)
                case "edit_address":
                    address = prompts.line(prompts.text("cli.address"))
                    return replace(request, base_url=address, provider="")
                case "choose_model":
                    return replace(request, model=self._model(action))
                case "choose_provider":
                    offered = action["providers"]
                    names = [provider["name"] for provider in offered]
                    picked = prompts.pick(action["label"], names)
                    return replace(request, provider=offered[picked]["id"])
                case name if name in _PAGES:
                    prompts.say(action["url"])
                    if has_browser():
                        webbrowser.open(action["url"])
                case name if name in _INFORM:
                    prompts.say(action.get("text") or f"  {action['command']}")
                case "open_settings_file":
                    prompts.say(str(config_path() / problem["title"]["values"]["file"]))
                case _:
                    return None

    def _model(self, action: dict[str, Any]) -> str:
        models = action.get("models")
        if not models:
            return self._prompts.line(self._prompts.text("cli.model"))
        return models[self._prompts.pick(action["label"], models)]


__all__ = ["Dialog"]
