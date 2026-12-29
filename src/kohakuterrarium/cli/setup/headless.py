"""``kt setup`` without questions: everything comes from flags."""

import argparse
import asyncio
import json
import os
from typing import Any

from kohakuterrarium.cli.asking import tell
from kohakuterrarium.cli.setup.attempt import print_problem, run_attempt
from kohakuterrarium.cli.setup.prompts import Prompts
from kohakuterrarium.studio.setup.connect.request import ConnectRequest
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.known_programs import PROGRAMS


def check(flow: SetupFlow, prompts: Prompts, lang: str, *, as_json: bool) -> int:
    """Print where setup stands; 0 when a model is connected."""
    view = asyncio.run(flow.view(lang, search=as_json))
    if as_json:
        prompts.say(json.dumps(view, ensure_ascii=False, indent=2))
    elif view["connected"]:
        name = view["model"] or view["defaults"]["creature"]
        prompts.say(prompts.text("cli.state.ready", model=name))
    elif view["model"]:
        prompts.say(prompts.text("cli.state.other", model=view["model"]))
    else:
        prompts.say(prompts.text("cli.state.needed"))
    return 0 if view["connected"] else 1


def connect(
    flow: SetupFlow, args: argparse.Namespace, prompts: Prompts, lang: str
) -> int:
    """Connect the source the flags name; 2 when a flag is missing."""
    if missing := _missing(args):
        tell(prompts.text("cli.missing_flag", source=args.source, flag=missing))
        return 2
    if args.source == "key" and not os.environ.get(args.key_env, "").strip():
        tell(prompts.text("problem.key_empty.title", variable=args.key_env))
        return 2
    event = run_attempt(flow, _request(args), prompts, lang, quiet=args.json)
    if event["type"] == "done" and args.start:
        asyncio.run(flow.choose_start(args.start))
    if args.json:
        prompts.say(json.dumps(event, ensure_ascii=False, indent=2))
    else:
        _print(event, prompts)
    return {"done": 0, "models": 2}.get(event["type"], 1)


def _missing(args: argparse.Namespace) -> str:
    match args.source:
        case "key" if not args.key_env:
            return "--key-env NAME"
        case "env" if not args.provider:
            return "--provider NAME"
        case "server" if not args.url:
            return "--url ADDRESS"
    return ""


def _request(args: argparse.Namespace) -> ConnectRequest:
    program = args.source in PROGRAMS
    return ConnectRequest(
        "program" if program else args.source,
        args.source if program else args.provider or "",
        key=os.environ.get(args.key_env or "", ""),
        base_url=args.url or "",
        model=args.model or "",
        api=args.api or "",
    )


def _print(event: dict[str, Any], prompts: Prompts) -> None:
    match event["type"]:
        case "problem":
            print_problem(prompts, event["problem"], explained=True)
        case "models":
            models = ", ".join(event["models"])
            prompts.say(prompts.text("cli.needs_model", models=models))
        case _:
            prompts.say(event["text"]["text"])


__all__ = ["check", "connect"]
