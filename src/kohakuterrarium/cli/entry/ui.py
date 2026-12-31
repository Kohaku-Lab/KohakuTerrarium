"""``kt ui``, the ktui front door; ``kt`` alone and the command ``kt-ui`` open it too.

* ``kt ui`` opens the launcher: running sessions in a KT server to attach to, recent saved
  sessions (search, resume, rename, delete), installed creatures and terrariums to start.
  With nothing to start yet it offers to install the starter package, and starts a plain
  creature without it or when it cannot be fetched. On a new install the first creature starts at once, and connecting a
  model is offered inside.
* ``kt ui <creature>`` starts it (``--add`` / ``--channel`` as in ``kt run``); with
  ``--daemon`` it runs in the background KT server and outlives the terminal.
* ``kt ui resume [query|--last]`` resumes a saved session.
* ``kt ui attach [session] [--url URL] [--creature NAME]`` joins a session running in a
  server; leaving detaches and the session goes on.

``--inline`` / ``--hybrid`` / ``--fullscreen`` override the remembered renderer for this run.
Equivalent to ``kt run <creature> --mode ktui`` / ``kt resume --mode ktui`` / ``kt attach``.
``kt cli`` and ``kt tui`` are this command opening inline / hybrid and full screen.
"""

import argparse
import asyncio
import os
import sys
import threading
from typing import Callable

from kohakuterrarium.cli.first_use import note_first_use
from kohakuterrarium.cli.entry.first import first_session, plain_session, ready_session
from kohakuterrarium.cli.parser.base import Parser
from kohakuterrarium.cli.parser.doors import (
    add_attach_args,
    add_resume_like_args,
    add_run_like_args,
)
from kohakuterrarium.launcher.outside.trust import trust_as_the_system_does
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.texts import system_language, text
from kohakuterrarium.terminal.launch.ktui_support import (
    RENDERER_ENV,
    ktui_unavailable,
)
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.log_files import keep_log_folder_small
from kohakuterrarium.utils.logging import configure_utf8_stdio
from kohakuterrarium.utils.process.limits import lift_process_limits
from kohakuterrarium.utils.process.startup_trace import mark as mark_startup

# kohakutui is optional for KT: what needs it is imported once it is known to be there
attach_cli = deferred("kohakuterrarium.terminal.launch.ktui_remote:attach_cli")
load_config = deferred(
    "kohakuterrarium.terminal.ktui.settings.remembered:KtuiConfig.load"
)
launch = deferred("kohakuterrarium.terminal.ktui.start.launcher:launch")
say = deferred("kohakuterrarium.terminal.ktui.words:say")
cli_say = deferred("kohakuterrarium.cli.words:say")

end_old_here = deferred(
    "kohakuterrarium.studio.sessions.deletion.recently_deleted:end_old_here"
)
daemon_cli = deferred("kohakuterrarium.cli.entry.daemon:daemon_cli")
install_cli = deferred("kohakuterrarium.cli.packages.packages:install_cli")
resolve_then_run = deferred("kohakuterrarium.cli.run.run:resolve_then_run")
resume_cli = deferred("kohakuterrarium.cli.resume.resume:resume_cli")
run_and_follow = deferred("kohakuterrarium.cli.entry.follow:run_and_follow")

OLD_DELETED_SECONDS = 60.0


RENDERERS = {
    "inline": "In the flow of the terminal, this once",
    "hybrid": "In the flow of the terminal, with pages in full screen, this once",
    "fullscreen": "In full screen, this once",
}


def remembered_renderer() -> str:
    return load_config().renderer


def _renderer_flags(parser: argparse.ArgumentParser) -> None:
    group = parser.add_mutually_exclusive_group()
    for name in RENDERERS:
        group.add_argument(
            f"--{name}",
            dest="renderer",
            action="store_const",
            const=name,
            help=RENDERERS[name],
        )


def parse(argv: list[str], prog: str = "kt ui") -> argparse.Namespace:
    verb = argv[0] if argv and argv[0] in ("resume", "attach") else ""
    parser = Parser(
        prog=f"{prog} {verb}".strip(),
        description="Talk to creatures in the terminal. Without anything else it shows what there is to go on with and to start.",
    )
    if verb == "resume":
        add_resume_like_args(parser)
    elif verb == "attach":
        add_attach_args(parser)
    else:
        add_run_like_args(parser)
        parser.add_argument(
            "--url",
            default=None,
            help="Address of a KT server whose sessions are shown too; with --daemon "
            "the one that runs the session",
        )
        parser.add_argument(
            "--daemon",
            action="store_true",
            help="Run the session in the KT server in the background: it goes on "
            "after /exit, and kt attach comes back to it",
        )
    _renderer_flags(parser)
    ns = parser.parse_args(argv[1:] if verb else argv)
    ns.verb = verb
    return ns


def _resume(ns: argparse.Namespace, query: str | None) -> int:
    log_level = getattr(ns, "log_level", "INFO")
    log_stderr = getattr(ns, "log_stderr", "auto")
    llm = getattr(ns, "llm", None)

    def start() -> int:
        return resume_cli(
            query,
            getattr(ns, "pwd", None),
            log_level,
            last=bool(getattr(ns, "last", False)),
            io_mode="ktui",
            llm=llm,
            log_stderr=log_stderr,
            missing_images=getattr(ns, "missing_images", None),
            all_parts=bool(getattr(ns, "all_parts", False)),
            here=bool(getattr(ns, "here", False)),
        )

    return run_and_follow(start, llm=llm, log_level=log_level, log_stderr=log_stderr)


def _run(ns: argparse.Namespace, ref: str) -> int:
    session = None if getattr(ns, "no_session", False) else getattr(ns, "session", None)
    log_level = getattr(ns, "log_level", "INFO")
    log_stderr = getattr(ns, "log_stderr", "auto")
    llm = getattr(ns, "llm", None)

    def start() -> int:
        return resolve_then_run(
            ref,
            io_mode="ktui",
            log_level=log_level,
            session=session,
            llm=llm,
            log_stderr=log_stderr,
            extra_creatures=list(getattr(ns, "add_creatures", None) or []),
            extra_channels=list(getattr(ns, "add_channels", None) or []),
            at=getattr(ns, "at", None),
            package_tools=bool(getattr(ns, "package_tools", False)),
        )

    return run_and_follow(start, llm=llm, log_level=log_level, log_stderr=log_stderr)


def _wants(package: str) -> bool | None:
    """Asks whether to install ``package``, the terminal being ours again; None: leave."""
    print(say("Nothing to start yet: no creature or terrarium is installed."))
    brings = "{package} brings ready ones; without it you start with a plain creature."
    print(say(brings, package=package))
    try:
        answer = input(say("Install {package} now?", package=package) + " [Y/n]: ")
    except (EOFError, KeyboardInterrupt):
        print()
        return None
    return answer.strip().lower() in {"", "y", "yes"}


def main(
    argv: list[str] | None = None,
    *,
    prog: str = "kt ui",
    preset: Callable[[str], str] | None = None,
) -> int:
    """Run ``kt ui``. ``kt cli`` / ``kt tui`` call it with their ``prog``
    and a ``preset`` that maps the remembered renderer to the one they open in."""
    configure_utf8_stdio(log=True)
    lift_process_limits(log=True)
    trust_as_the_system_does()
    note_first_use()
    keep_log_folder_small()
    ns = parse(sys.argv[1:] if argv is None else argv, prog)
    mark_startup("parser_ready", surface="ktui")
    if reason := ktui_unavailable():
        print(reason, file=sys.stderr)
        return 1
    # Deleted sessions whose days are over go while the terminal is in use.
    old = threading.Timer(OLD_DELETED_SECONDS, end_old_here)
    old.daemon = True
    old.start()
    load_config().speak()
    if not ns.renderer and preset is not None:
        ns.renderer = preset(remembered_renderer())
    if ns.renderer:
        os.environ[RENDERER_ENV] = ns.renderer
    match ns.verb:
        case "resume":
            return _resume(ns, ns.query)
        case "attach":
            return attach_cli(ns.session, ns.url, ns.creature, ns.renderer)
    if ns.daemon:
        if not ns.agent_path:
            unnamed = "Name the creature or team that is to run in the background."
            print(cli_say(unnamed))
            return 2
        return daemon_cli(ns, ns.agent_path)
    if ns.agent_path:
        return _run(ns, ns.agent_path)
    if not (is_terminal(sys.stdin) and is_terminal(sys.stdout)):
        needs = "Choosing from a list needs a terminal. Name the creature: {command}"
        print(cli_say(needs, command=f"{prog} @kt-biome/creatures/general"))
        return 2
    if not ns.url and (creature := first_session(SetupFlow())):
        return _run(ns, creature)
    chosen = asyncio.run(launch(ns.url))
    if chosen is not None and chosen[0] == "install":
        wants = _wants(chosen[1])
        if not wants:
            print(say("`kt install {package}` adds it later.", package=chosen[1]))
        if wants is None:
            return 0
        if not wants:
            return _run(ns, plain_session(SetupFlow()))
        print(text("cli.installing", system_language(), package=chosen[1]))
        if install_cli(chosen[1], ways=False):
            print()
            print(say("You start with a plain creature for now."))
            print(say("`kt install {package}` adds it later.", package=chosen[1]))
            return _run(ns, plain_session(SetupFlow()))
        if creature := ready_session(SetupFlow()):
            return _run(ns, creature)
        chosen = asyncio.run(launch(ns.url))
    if chosen is None:
        return 0
    verb, value = chosen
    match verb:
        case "install":
            said = "There is still nothing to start; `kt list` shows what is installed."
            print(say(said))
            return 1
        case "attach":
            url, _, session_id = value.partition("|")
            return attach_cli(session_id, url, None, ns.renderer)
        case "resume":
            return _resume(ns, value)
        case _:
            return _run(ns, value)


if __name__ == "__main__":
    sys.exit(main())
