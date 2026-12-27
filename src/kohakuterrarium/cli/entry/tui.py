"""``kt tui`` (also the command ``kt-tui``): the full-screen front door.

With kohakutui installed it is ktui (``kt ui``) opening full screen. Without it, and as
``legacy-tui``, it is the Textual TUI: ``kt run <creature> --mode tui`` with an optional
creature (startup picker when omitted) and a leading ``resume`` verb.
"""

import sys

from kohakuterrarium.cli.first_use import note_first_use
from kohakuterrarium.cli.parser.doors import parse_standalone_args
from kohakuterrarium.launcher.outside.trust import trust_as_the_system_does
from kohakuterrarium.terminal.launch.ktui_support import (
    ktui_too_old,
    ktui_unavailable,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.log_files import keep_log_folder_small
from kohakuterrarium.utils.logging import configure_utf8_stdio
from kohakuterrarium.utils.process.limits import lift_process_limits
from kohakuterrarium.utils.process.startup_trace import mark as mark_startup

resume_cli = deferred("kohakuterrarium.cli.resume.resume:resume_cli")
ui_main = deferred("kohakuterrarium.cli.entry.ui:main")
resolve_then_run = deferred("kohakuterrarium.cli.run.run:resolve_then_run")


def main(argv: list[str] | None = None) -> int:
    """``kt tui``: ktui (full screen); the full-screen Textual TUI when kohakutui is not installed."""
    if ktui_unavailable():
        if too_old := ktui_too_old():
            print(too_old, file=sys.stderr)
        return legacy_main(argv, prog="kt tui")
    return ui_main(argv, prog="kt tui", preset=fullscreen)


def legacy_main(argv: list[str] | None = None, prog: str = "legacy-tui") -> int:
    """Run the standalone TUI entry point."""
    configure_utf8_stdio(log=True)
    lift_process_limits(log=True)
    trust_as_the_system_does()
    note_first_use()
    keep_log_folder_small()
    args = parse_standalone_args(prog=prog, argv=argv)
    mark_startup("parser_ready", surface="tui")
    if args.resume:
        return resume_cli(
            args.query,
            args.pwd,
            args.log_level,
            last=args.last,
            io_mode="tui",
            llm=args.llm,
            log_stderr=args.log_stderr,
            missing_images=args.missing_images,
            all_parts=args.all_parts,
        )
    session = None if args.no_session else args.session
    return resolve_then_run(
        args.agent_path,
        io_mode="tui",
        log_level=args.log_level,
        session=session,
        llm=args.llm,
        log_stderr=args.log_stderr,
        extra_creatures=args.add_creatures,
        extra_channels=args.add_channels,
        at=args.at,
        package_tools=args.package_tools,
    )


def fullscreen(_remembered: str) -> str:
    """kt tui always opens full screen."""
    return "fullscreen"


if __name__ == "__main__":
    sys.exit(main())
