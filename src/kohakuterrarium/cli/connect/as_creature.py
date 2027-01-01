"""``kt link add``: Claude Code, Codex or Antigravity as a creature that KT starts."""

import argparse
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.cli.setup.attempt import print_problem
from kohakuterrarium.cli.setup.prompts import Prompts, in_terminal
from kohakuterrarium.cli.words import say
from kohakuterrarium.studio.setup.texts import system_language
from kohakuterrarium.utils.network.address import named

# How ``kt link add`` calls a program, beside the name of its provider.
NAMES = {"claude": "claude-code", "antigravity": "agy"}
SIGN_IN = "kt login codex"

Request = Callable[..., Any]


def add(request: Request, session: Callable[[], str], args: argparse.Namespace) -> bool:
    """Bring one into a session, or into a new one in this folder while none is open.

    ``request(method, path, **more)`` asks the server, ``session()`` names the session
    that is meant, empty without one. False when something has to be done first, which
    was printed.
    """
    lang = system_language()
    prompts = Prompts(lang)
    programs = request("GET", "programs", params={"lang": lang})
    program = _chosen(prompts, programs, args.program)
    prepared = _prepared(request, prompts, program, lang)
    if prepared is None:
        return False
    model = _model(prompts, prepared, args)
    where = named(session())
    body = {"config_path": prepared["creature"], "llm": model, "watched": True}
    if where:
        there = request("GET", f"sessions/active/{where}/creatures")
        name = _free(args.name or program["id"], {one["name"] for one in there})
        path = f"sessions/active/{where}/creatures"
        request("POST", path, json={**body, "name": name}, timeout=None)
        print(say("{name} works in the session now ({model}).", name=name, model=model))
        return True
    name = args.name or program["id"]
    here = {"name": name, "name_suggested": True, "pwd": str(Path.cwd())}
    started = request(
        "POST", "sessions/active/creature", json={**body, **here}, timeout=None
    )
    said = (
        "No session was open: {name} works in a new one ({model}). Open it: {command}"
    )
    command = f"kt attach {started['session_id']}"
    print(say(said, name=name, model=model, command=command))
    return True


def _chosen(
    prompts: Prompts, programs: list[dict[str, Any]], wanted: str
) -> dict[str, Any]:
    wanted = NAMES.get(wanted, wanted)
    if not wanted:
        rows = [f"{one['name']} · {one['detail']}" for one in programs]
        return programs[prompts.pick(say("Which one works in this team?"), rows)]
    return next(one for one in programs if one["id"] == wanted)


def _prepared(
    request: Request, prompts: Prompts, program: dict[str, Any], lang: str
) -> dict[str, Any] | None:
    if not program["usable"]:
        prompts.say(program["how"])
        return None
    if program["installs"]:
        prompts.say(prompts.text("cli.installing", package=program["package"]))
    path = f"programs/{program['id']}/prepare"
    found = request("POST", path, params={"lang": lang}, timeout=None)
    if problem := found.get("problem"):
        print_problem(prompts, problem, explained=True)
        for action in problem["actions"]:
            if command := action.get("command"):
                prompts.say(f"  {command}")
            elif action["id"] == "sign_in":
                prompts.say(f"  {SIGN_IN}")
        return None
    return found


def _model(prompts: Prompts, prepared: dict[str, Any], args: argparse.Namespace) -> str:
    """The named model, the one picked in a terminal, or the one chosen beforehand."""
    models = [one["id"] for one in prepared["models"]]
    if args.model:
        named = [one for one in models if args.model in (one, one.partition("/")[2])]
        return named[0] if named else args.model
    if not in_terminal() or len(models) < 2:
        return prepared["model"]
    models.sort(key=lambda one: one != prepared["model"])
    title = say("Its model (enter: {model})", model=models[0])
    return models[prompts.pick(title, models)]


def _free(name: str, taken: set[str]) -> str:
    free, number = name, 2
    while free in taken:
        free, number = f"{name}-{number}", number + 1
    return free


__all__ = ["NAMES", "add"]
