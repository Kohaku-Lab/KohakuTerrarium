"""The ``kt setup`` command."""

import argparse
import asyncio
import sys
from pathlib import Path

from kohakuterrarium.cli.entry.first import enter_first_folder
from kohakuterrarium.cli.entry.open import open_creature, open_lessons
from kohakuterrarium.cli.setup import headless
from kohakuterrarium.cli.setup.dialog import DEMO, Dialog
from kohakuterrarium.cli.setup.prompts import Left, Prompts
from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.start import practice_folder
from kohakuterrarium.studio.setup.texts import LANGUAGES, system_language
from kohakuterrarium.studio.setup.tutorial import run
from kohakuterrarium.terrarium.engine.cli.ktui_support import ktui_unavailable


def in_terminal() -> bool:
    """Whether somebody can read the questions and answer them."""
    # a program without a console has no streams at all
    return all(stream and stream.isatty() for stream in (sys.stdin, sys.stdout))


def setup_cli(args: argparse.Namespace) -> int:
    """Connect a model, by questions or by flags."""
    lang = args.lang or system_language()
    prompts = Prompts(lang)
    flow = SetupFlow()
    if args.forget:
        flow.withdraw(args.forget)
        prompts.say(prompts.text("cli.forgotten", source=args.forget))
        return 0
    if args.check:
        return headless.check(flow, prompts, lang, as_json=args.json)
    if args.if_needed and not flow.needed():
        return 0
    if args.approvals:
        flow.choose_approvals(args.approvals)
        if not args.source:
            chosen = f"default.approvals.{args.approvals}"
            prompts.say(prompts.text(chosen))
            return 0
    if args.source:
        return headless.connect(flow, args, prompts, lang)
    if not in_terminal():
        print(prompts.text("cli.needs_terminal"), file=sys.stderr)
        return 2
    if args.tutorial:
        return _lessons(prompts, lang)
    return guided_setup(lang)


def guided_setup(lang: str = "") -> int:
    """Ask everything in this terminal, then open the first session."""
    lang = lang or system_language()
    flow, prompts = SetupFlow(), Prompts(lang)
    try:
        return _ask(flow, prompts, lang)
    except (Left, KeyboardInterrupt):
        view = asyncio.run(flow.view(lang))
        if not view["connected"]:
            prompts.say(prompts.text("cli.left"))
            return 1
        return 0


def _ask(flow: SetupFlow, prompts: Prompts, lang: str) -> int:
    view = asyncio.run(flow.view(lang))
    if view["connected"]:
        name = view["model"] or view["defaults"]["creature"]
        if not prompts.yes(prompts.text("cli.already", model=name)):
            return 0
    dialog = Dialog(flow, prompts, lang)
    if (event := dialog.connect()) is DEMO:
        return _lessons(prompts, lang, demo=True)
    creature = event["creature"]
    dialog.choose_approvals()
    if not creature:
        try:
            creature = dialog.choose_creature()
        except (KTError, OSError) as error:
            prompts.say(prompts.text("cli.details", text=str(error)))
            return 1
        if not creature:
            return _lessons(prompts, lang)
    return _start(flow, prompts, lang, creature)


def _lessons(prompts: Prompts, lang: str, *, demo: bool = False) -> int:
    """Open the tutorial. Where ktui is missing, say beforehand what to type."""
    creature = run.begin(lang, demo=demo)
    if ktui_unavailable():
        for title, message in run.outline(lang):
            prompts.say(f"  {title}: {message}")
        run.leave()
    return open_lessons(str(creature), str(practice_folder()))


def _start(flow: SetupFlow, prompts: Prompts, lang: str, creature: str) -> int:
    """Open the first session, in the practice folder when this one does not fit."""
    view = asyncio.run(flow.view(lang, here=Path.cwd()))
    prompts.say()
    prompts.say(view["defaults"]["creature_text"]["text"])
    prompts.say(view["defaults"]["folder_text"]["text"])
    prompts.say(view["defaults"]["approvals_text"]["text"])
    if not prompts.yes(prompts.text("cli.start_now"), default=True):
        command = f"kt-ui {creature}"
        prompts.say(prompts.text("cli.next", command=command))
        return 0
    enter_first_folder(flow)
    return open_creature(creature)


def add_setup_subparser(subparsers) -> None:
    parser = subparsers.add_parser(
        "setup",
        help="Connect a model: sign in, use a key or a local server, then start",
        description="Connect a model. Asks in a terminal; with --source it asks nothing.",
    )
    parser.add_argument(
        "--source", choices=headless.SOURCES, help="what to connect, without questions"
    )
    parser.add_argument("--provider", help="the company of the key, e.g. openai")
    parser.add_argument(
        "--key-env", metavar="NAME", help="environment variable that holds the key"
    )
    parser.add_argument("--url", help="address of a model server (--source server)")
    parser.add_argument("--model", help="the model to use")
    parser.add_argument(
        "--start",
        choices=("ready", "own"),
        help="begin with the creatures of kt-biome, or with one of your own",
    )
    parser.add_argument(
        "--approvals",
        choices=("ask", "free"),
        help="whether creatures ask before they change something; free: none ever asks",
    )
    parser.add_argument(
        "--tutorial",
        action="store_true",
        help="five short lessons in a practice folder; a demo without a model",
    )
    parser.add_argument(
        "--check", action="store_true", help="only say whether a model is connected"
    )
    parser.add_argument(
        "--if-needed",
        action="store_true",
        help="do nothing when KT was set up or used before",
    )
    parser.add_argument(
        "--json", action="store_true", help="print the result as JSON for programs"
    )
    parser.add_argument(
        "--forget",
        choices=tuple(login_consent.SOURCES),
        help="stop using the login of another application",
    )
    parser.add_argument(
        "--lang", choices=tuple(LANGUAGES), help="language of the texts"
    )


__all__ = ["add_setup_subparser", "setup_cli"]
