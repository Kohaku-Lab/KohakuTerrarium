"""The ``kt setup`` command."""

import argparse
import asyncio
import sys
from pathlib import Path

from kohakuterrarium.cli.entry.first import enter_first_folder
from kohakuterrarium.cli.entry.open import open_creature, open_lessons
from kohakuterrarium.cli.setup import headless
from kohakuterrarium.cli.setup.dialog import DEMO, Dialog
from kohakuterrarium.cli.setup.prompts import Left, Prompts, in_terminal
from kohakuterrarium.errors import KTError
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.start import practice_folder
from kohakuterrarium.studio.setup.texts import system_language
from kohakuterrarium.terminal.launch.ktui_support import ktui_unavailable
from kohakuterrarium.utils.deferred import deferred

add_gem_subparser = deferred("kohakuterrarium.cli.parser.gem:add_gem_subparser")
gem_cli = deferred("kohakuterrarium.cli.gem.gem:gem_cli")
begin_tutorial = deferred("kohakuterrarium.studio.setup.tutorial.run:begin")
tutorial_outline = deferred("kohakuterrarium.studio.setup.tutorial.run:outline")
leave_tutorial = deferred("kohakuterrarium.studio.setup.tutorial.run:leave")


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
    to_gem = dialog.wants_gem()
    if (event := dialog.connect()) is DEMO:
        return _lessons(prompts, lang, demo=True)
    if to_gem:
        return _start_gem(prompts)
    if event["stays"] and not flow.fresh():
        return 0
    creature = event["creature"]
    dialog.choose_approvals()
    if not creature:
        try:
            if begins := flow.chosen_start():
                creature = asyncio.run(flow.choose_start(begins))
            else:
                creature = dialog.choose_creature()
        except (KTError, OSError) as error:
            prompts.say(prompts.text("cli.details", text=str(error)))
            return 1
        if not creature:
            return _lessons(prompts, lang)
    return _start(flow, prompts, lang, creature)


def _lessons(prompts: Prompts, lang: str, *, demo: bool = False) -> int:
    """Open the tutorial. Where ktui is missing, say beforehand what to type."""
    creature = begin_tutorial(lang, demo=demo)
    if ktui_unavailable():
        for title, message in tutorial_outline(lang):
            prompts.say(f"  {title}: {message}")
        leave_tutorial()
    return open_lessons(str(creature), str(practice_folder()))


def _start_gem(prompts: Prompts) -> int:
    """Start the first Gems, or say how to do it later."""
    if not prompts.yes(prompts.text("cli.start_now"), default=True):
        prompts.say(prompts.text("cli.next", command="kt gems new"))
        return 0
    parser = argparse.ArgumentParser()
    add_gem_subparser(parser.add_subparsers())
    return gem_cli(parser.parse_args(["gems", "new"]))


def _start(flow: SetupFlow, prompts: Prompts, lang: str, creature: str) -> int:
    """Open the first session, in the practice folder when this one does not fit."""
    view = asyncio.run(flow.view(lang, here=Path.cwd()))
    prompts.say()
    prompts.say(view["defaults"]["creature_text"]["text"])
    prompts.say(view["defaults"]["folder_text"]["text"])
    prompts.say(view["defaults"]["approvals_text"]["text"])
    if not prompts.yes(prompts.text("cli.start_now"), default=True):
        command = f"kt ui {creature}"
        prompts.say(prompts.text("cli.next", command=command))
        return 0
    enter_first_folder(flow)
    return open_creature(creature)


__all__ = ["setup_cli"]
