"""Every ``kt`` command: who defines its options and what runs it.

A command's code is imported when the command runs, so ``kt`` starts with the
parser alone.
"""

import argparse
from dataclasses import dataclass
from operator import attrgetter
from typing import Any

from kohakuterrarium.cli.parser.base import Parser
from kohakuterrarium.utils.deferred import load

_CLI = "kohakuterrarium.cli"


@dataclass(frozen=True, slots=True)
class Command:
    """One command; called with the parsed arguments, it runs and gives the exit code.

    ``options`` names a function of ``cli/parser/``, ``runs`` one of ``cli/``.
    ``takes`` lists the arguments that function gets; empty stands for all of
    them in one ``Namespace``.
    """

    options: str
    runs: str
    takes: tuple[str, ...] = ()

    def add_options(self, subparsers: Any) -> None:
        """Add the command, and those defined with it, to the parser."""
        load(f"{_CLI}.parser.{self.options}")(subparsers)

    def handler(self) -> Any:
        """The function that runs the command."""
        return load(f"{_CLI}.{self.runs}")

    def __call__(self, args: argparse.Namespace) -> int:
        given = [attrgetter(name)(args) for name in self.takes] or [args]
        return self.handler()(*given)


_HISTORY = Command("history:add_history_subparsers", "history:dispatch_history")

# In the order ``kt --help`` lists them.
COMMANDS: dict[str, Command] = {
    "run": Command("run:add_run", "entry.command:run_command"),
    "ui": Command("run:add_doors", "entry.ui:main", ("argv",)),
    "cli": Command("run:add_doors", "entry.cli:main", ("argv",)),
    "tui": Command("run:add_doors", "entry.tui:main", ("argv",)),
    "shims": Command("program:add_shims_subparser", "install.shims:shims_cli"),
    "open": Command("program:add_open_subparser", "open_in_app:open_cli", ("paths",)),
    "link": Command("link:add_link_subparser", "link:link_cli"),
    "mcp-serve": Command("mcp:add_mcp_serve_subparser", "mcp.serve:mcp_serve_cli"),
    "list": Command("package:add_list", "packages.packages:list_cli", ("path",)),
    "info": Command(
        "package:add_info", "packages.packages:show_agent_info_cli", ("agent_path",)
    ),
    "resume": Command("run:add_resume", "entry.command:resume_command"),
    "setup": Command("model:add_setup_subparser", "setup.command:setup_cli"),
    "doctor": Command("model:add_doctor_subparser", "doctor.doctor:dispatch_doctor"),
    "triage": Command(
        "triage:add_triage_subparser", "doctor.triage:triage_cli", ("agent", "model")
    ),
    "validate": Command("model:add_validate", "validate:validate_cli", ("target",)),
    "attach": Command("run:add_attach", "entry.command:attach_command"),
    "login": Command("model:add_login", "auth:login_cli", ("provider", "device_auth")),
    "install": Command(
        "package:add_install",
        "packages.packages:install_cli",
        ("source", "editable", "name", "no_deps"),
    ),
    "uninstall": Command(
        "package:add_uninstall", "packages.packages:uninstall_cli", ("name",)
    ),
    "update": Command(
        "package:add_update", "packages.packages:update_cli", ("target", "all")
    ),
    "edit": Command("package:add_edit", "packages.packages:edit_cli", ("target",)),
    "history": _HISTORY,
    "search": _HISTORY,
    "embedding": _HISTORY,
    "usage": Command("history:add_usage", "usage:usage_cli"),
    "memory": _HISTORY,
    "web": Command("server:add_web", "entry.command:web_command"),
    "app": Command("server:add_app", "entry.command:app_command"),
    "model": Command("model:add_model", "model:model_cli"),
    "extension": Command("package:add_extension", "extension.extension:extension_cli"),
    "marketplace": Command(
        "package:add_marketplace", "packages.marketplace:marketplace_cli"
    ),
    "mcp": Command("mcp:add_mcp", "identity.mcp:mcp_cli"),
    "drive": Command("drive:add_drive_subparser", "drive:drive_cli"),
    "gems": Command("gem:add_gem_subparser", "gem.gem:gem_cli"),
    "config": Command("config:add_config_subparser", "config.config:config_cli"),
    "serve": Command("server:add_serve_subparser", "serve.serve:serve_cli"),
    "lab-client": Command(
        "lab:add_lab_client_subparser", "worker.lab_client:lab_client_cli"
    ),
    "host": Command("lab:add_host_alias", "serve.aliases:dispatch_host_alias"),
    "join": Command("lab:add_join_subparser", "worker.join:join_cli"),
    "machine": Command("lab:add_machine_subparser", "machine.command:machine_cli"),
    "client": Command("lab:add_client_alias", "worker.lab_client:lab_client_cli"),
    "service": Command("lab:add_service_subparser", "worker.service:service_cli"),
    "admin": Command("admin:add_admin_subparser", "admin.admin:admin_cli"),
    "self-update": Command(
        "program:add_self_update_subparser", "install.self_update:self_update_cli"
    ),
    "self-uninstall": Command(
        "program:add_self_uninstall_subparser", "uninstall.command:self_uninstall_cli"
    ),
    "__run-server": Command("server:add_run_server", "serve.serve:run_server_internal"),
    "__serve-at-login": Command("server:add_run_at_login", "at_login.run:run_at_login"),
}


def build_parser(only: str | None = None) -> argparse.ArgumentParser:
    """The ``kt`` argument parser, with every command or with one of them."""
    parser = Parser(
        prog="kt",
        description=(
            "KohakuTerrarium (KT): creatures, each with a model, tools and a folder, "
            "work for you alone or together. New here? Start with: kt setup"
        ),
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="Show KohakuTerrarium version and runtime identity information",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Show additional details for commands that support verbose output",
    )
    subparsers = parser.add_subparsers(
        dest="command", title="commands", metavar="COMMAND"
    )
    wanted = [COMMANDS[only]] if only in COMMANDS else COMMANDS.values()
    added: set[str] = set()
    for command in wanted:
        if command.options not in added:
            added.add(command.options)
            command.add_options(subparsers)
    return parser


__all__ = ["COMMANDS", "Command", "build_parser"]
