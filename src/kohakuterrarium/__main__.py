"""KohakuTerrarium entry point.

Dispatch ``python -m kohakuterrarium`` to the Briefcase launcher when the
embedded runtime has no CLI arguments; otherwise run the normal CLI.
"""

import argparse
import os
import sys
from pathlib import Path


def _configure_mcp_environment(argv: list[str]) -> None:
    """Select the MCP configuration root before framework logging initializes."""
    if not argv or argv[0] != "mcp-serve":
        return
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--home-dir", type=Path)
    args, _ = parser.parse_known_args(argv[1:])
    if args.home_dir is not None:
        os.environ["KT_CONFIG_DIR"] = str(args.home_dir.expanduser().resolve())


_configure_mcp_environment(sys.argv[1:])

from kohakuterrarium.doors import told_of_install
from kohakuterrarium.hosting.ending import one_command
from kohakuterrarium.utils.log_files import keep_log_folder_small
from kohakuterrarium.utils.logging import configure_utf8_stdio
from kohakuterrarium.utils.process.interpreter import executable_is_stub
from kohakuterrarium.utils.process.limits import lift_process_limits


@told_of_install
def main() -> int:
    configure_utf8_stdio(log=True)
    lift_process_limits(log=True)
    keep_log_folder_small()
    if executable_is_stub() and len(sys.argv) <= 1:
        from kohakuterrarium.__briefcase__ import main as briefcase_main

        briefcase_main()
        return 0

    from kohakuterrarium.cli import main as cli_main

    with one_command():
        return cli_main()


if __name__ == "__main__":
    sys.exit(main())
