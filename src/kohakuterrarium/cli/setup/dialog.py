"""The questions of ``kt setup``, one numbered list at a time."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.cli.setup.attempt import print_problem, run_attempt
from kohakuterrarium.cli.setup.prompts import Left, Prompts
from kohakuterrarium.llm.sign_in.browser import has_browser
from kohakuterrarium.studio.lessons.kept import choose_way, kept
from kohakuterrarium.studio.lessons.lessons import WAYS
from kohakuterrarium.studio.setup.connect.address import is_near
from kohakuterrarium.studio.setup.connect.choice import (
    INFORM,
    PAGES,
    changed,
    described,
    finishing,
    request_for,
)
from kohakuterrarium.studio.setup.connect.request import ConnectRequest
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.offers import STARTER
from kohakuterrarium.studio.setup.programs import not_installed
from kohakuterrarium.utils.browser_page import shown_in_browser
from kohakuterrarium.utils.config_dir import config_path, saved_sessions_dir

DEMO = {"type": "demo"}
TAKE = {"type": "take"}
_, GEM = WAYS


class Dialog:
    """Leads from nothing to a connected model and a first creature."""

    def __init__(self, flow: SetupFlow, prompts: Prompts, lang: str) -> None:
        self._flow = flow
        self._prompts = prompts
        self._lang = lang

    def wants_gem(self) -> bool:
        """Ask somebody new once what they want first; whether it is a Gems."""
        known = kept(saved_sessions_dir())
        if known.way or not known.new:
            return False
        question = asyncio.run(self._flow.view(self._lang))["way"]
        options = [
            f"{option['title']['text']}\n     {option['detail']['text']}"
            for option in question["options"]
        ]
        self._prompts.say()
        picked = self._prompts.pick(question["title"]["text"], options)
        way = question["options"][picked]["id"]
        choose_way(way)
        return way == GEM

    def connect(self) -> dict[str, Any]:
        """Ask until something answers; returns the ``done`` event, or ``DEMO``."""
        while True:
            request = self._choose_source()
            if request is DEMO:
                return DEMO
            if event := self._carry_out(request):
                return event

    def _carry_out(self, request: ConnectRequest | None) -> dict[str, Any] | None:
        """Try until the ``done`` event or ``DEMO``; None goes back to the list."""
        while request is not None:
            event = self._attempt(request)
            match event["type"]:
                case "done":
                    self._prompts.say(event["text"]["text"])
                    return event
                case "models":
                    models = event["models"]
                    picked = self._prompts.pick(event["title"]["text"], models)
                    request = changed(
                        request, "choose_model", models[picked], event.get("set")
                    )
                case _:
                    request = self._after_problem(request, event["problem"])
                    if request is DEMO:
                        return DEMO
        return None

    def finish_others(self) -> None:
        """Go on with what else was asked for and is not connected, until the user has
        enough."""
        prompts = self._prompts
        while rows := asyncio.run(self._flow.view(self._lang))["installs"]:
            options = [row["text"] for row in rows]
            options.append(prompts.text("installs.enough"))
            prompts.say()
            picked = prompts.pick(prompts.text("installs.title"), options)
            if picked == len(rows):
                return
            if rows[picked]["id"] == STARTER:
                self._take(STARTER)
            else:
                here = has_browser()
                self._carry_out(finishing(rows[picked], same_computer=here))

    def choose_approvals(self) -> None:
        """Ask once whether creatures ask before they change something."""
        question = asyncio.run(self._flow.view(self._lang))["approvals"]
        if question["answered"]:
            return
        prompts = self._prompts
        options = [
            f"{option['title']['text']}\n     {option['detail']['text']}"
            for option in question["options"]
        ]
        options.append(prompts.text("ktui.later"))
        prompts.say()
        prompts.say(question["detail"]["text"])
        picked = prompts.pick(question["title"]["text"], options)
        answers = [*(option["id"] for option in question["options"]), "later"]
        self._flow.choose_approvals(answers[picked])

    def choose_creature(self) -> str:
        """Ask how to begin; the creature to start with, empty for the tutorial.

        Raises :class:`Left` for "later". Asks again when the ready-made creatures cannot be fetched.
        """
        view = asyncio.run(self._flow.view(self._lang))
        start = view["start"]
        options = [
            f"{option['title']['text']}\n     {option['detail']['text']}"
            for option in start["options"]
        ]
        offers = not view["lessons_over"]
        if offers:
            texts = view["texts"]
            lessons = [texts[name]["text"] for name in ("tutorial_title", "tutorial")]
            options.append("\n     ".join(lessons))
        later = [self._prompts.text(name) for name in ("ktui.later", "cli.later_start")]
        options.append("\n     ".join(later))
        while True:
            self._prompts.say()
            number = self._prompts.pick(start["title"]["text"], options)
            if number == len(options) - 1:
                raise Left
            if number == len(start["options"]):
                return ""
            picked = start["options"][number]["id"]
            if picked != "ready" or start["available"]:
                return asyncio.run(self._flow.choose_start(picked))
            package = start["package"]
            self._prompts.say(self._prompts.text("cli.installing", package=package))
            try:
                return asyncio.run(self._flow.choose_start(picked))
            except Exception as error:
                failed = not_installed(package, error).problem
                print_problem(self._prompts, failed.view(self._lang))

    def _choose_source(self) -> ConnectRequest | dict[str, Any] | None:
        view = asyncio.run(self._flow.view(self._lang, here=Path.cwd(), search=True))
        texts = view["texts"]
        say = self._prompts.say
        say()
        say(texts["title"]["text"])
        say(texts["intro"]["text"])
        if back := self._flow.way_back(self._lang):
            say(back)
        sources = [*view["found"], *view["other"]]
        heading = ""
        for number, source in enumerate(sources, start=1):
            if source["part"] != heading:
                heading = source["part"]
                say()
                say(texts[heading]["text"])
            say(f"  {number}. {source['title']['text']}")
            say(f"     {described(source)}")
        choices: list[dict[str, Any] | None] = [*sources]
        starter = view["starter"]
        about = f"{starter['detail']} {starter['state_text']}"
        say()
        say(texts["recommended"]["text"])
        if starter["state"] == "installed":
            say(f"  {starter['title']} ({STARTER})")
        else:
            choices.append(TAKE)
            say(f"  {len(choices)}. {starter['title']} ({STARTER})")
        say(f"     {about}")
        say()
        choices.append(DEMO)
        say(f"  {len(choices)}. {texts['demo_title']['text']}")
        say(f"     {texts['demo']['text']}")
        choices.append(None)
        say(f"  {len(choices)}. {self._prompts.text('ktui.later')}")
        say(f"     {self._prompts.text('cli.later_connect')}")
        say()
        picked = choices[self._prompts.choose(choices)]
        if picked is None:
            raise Left
        if picked is TAKE:
            self._take(STARTER)
            return None
        return DEMO if picked is DEMO else self._request(picked)

    def _take(self, package: str) -> None:
        """Install a recommended package and say what came of it."""
        self._prompts.say(self._prompts.text("cli.installing", package=package))
        taken = asyncio.run(self._flow.take(package, self._lang))
        if problem := taken["problem"]:
            print_problem(self._prompts, problem)
        else:
            self._prompts.say(taken["offer"]["done"])

    def _request(self, source: dict[str, Any]) -> ConnectRequest | None:
        """What to send for a picked source; None goes back to the list."""
        prompts = self._prompts
        match source["kind"]:
            case _ if source["elsewhere"]:
                prompts.say(source["how"])
                return None
            case "key":
                width = max(len(page["name"]) for page in source["pages"])
                for page in source["pages"]:
                    urls = "  ".join(one["url"] for one in page["pages"])
                    prompts.say(f"  {page['name']:<{width}}  {urls}")
                key = prompts.secret(prompts.text("cli.key"))
                return request_for(source, value=key) if key else None
            case "address":
                return self._address(source)
            case "grok":
                prompts.say(source["detail"]["text"])
                return None
            case "program" if not source["usable"]:
                prompts.say(source["how"])
                return None
        return request_for(source, same_computer=has_browser())

    def _address(self, source: dict[str, Any]) -> ConnectRequest | None:
        """The address, and for one outside this network its API and its key."""
        prompts = self._prompts
        address = prompts.line(prompts.text("cli.address"))
        if not address:
            return None
        api, key = "", ""
        if not is_near(address):
            options = source["apis"]["options"]
            titles = [option["title"] for option in options]
            api = options[prompts.pick(source["apis"]["title"], titles)]["id"]
            key = prompts.secret(prompts.text("cli.key_optional"))
        return request_for(source, value=address, key=key, api=api)

    def _attempt(self, request: ConnectRequest) -> dict[str, Any]:
        self._prompts.say()
        return run_attempt(self._flow, request, self._prompts, self._lang)

    def _after_problem(
        self, request: ConnectRequest, problem: dict[str, Any]
    ) -> ConnectRequest | dict[str, Any] | None:
        """Carry out an action; None goes back to the list of sources."""
        prompts = self._prompts
        print_problem(prompts, problem)
        actions = problem["actions"]
        while True:
            labels = [action["label"] for action in actions]
            prompts.say()
            action = actions[prompts.pick(prompts.text("cli.or_choose"), labels)]
            given = action.get("set")
            match action["id"]:
                case "retry" | "new_code" | "by_browser":
                    return changed(request, action["id"], given=given)
                case "demo":
                    return DEMO
                case "edit_key":
                    key = prompts.secret(prompts.text("cli.key"))
                    return changed(request, "edit_key", key)
                case "edit_address":
                    address = prompts.line(prompts.text("cli.address"))
                    return changed(request, "edit_address", address)
                case "choose_model":
                    model = self._model(action)
                    return changed(request, "choose_model", model, given)
                case "choose_provider":
                    offered = action["providers"]
                    names = [provider["name"] for provider in offered]
                    picked = prompts.pick(action["label"], names)
                    chosen = offered[picked]["id"]
                    return changed(request, "choose_provider", chosen)
                case name if name in PAGES:
                    prompts.say(action["url"])
                    if has_browser():
                        shown_in_browser(action["url"])
                case name if name in INFORM:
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


__all__ = ["DEMO", "Dialog"]
