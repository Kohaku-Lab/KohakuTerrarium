"""Options of the commands for several machines."""

import argparse

from kohakuterrarium.cli.parser.numbers import pause

_NAME = "for --client: the worker's name (systemd: worker-1 when not given)"
_SERVICE_HOME = "config folder; for --client the parent of the workers' folders"


def _worker_options(parser: argparse.ArgumentParser) -> None:
    """Register Lab worker options on a parser."""
    # Connection fields remain optional here because environment or YAML layers
    # may supply them; validation runs after those layers are merged.
    parser.add_argument(
        "--host",
        default="",
        help="lab-host WebSocket URL, e.g. ws://127.0.0.1:8100",
    )
    parser.add_argument(
        "--token",
        default="",
        help="shared token (must match the lab-host's --lab-token)",
    )
    parser.add_argument(
        "--name",
        default="",
        help="this worker's name on the host, unique there (default: this computer's)",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Default: WARNING in a terminal, else INFO",
    )
    parser.add_argument(
        "--heartbeat-interval",
        type=pause,
        default=5.0,
        help="seconds between heartbeats (default 5.0)",
    )
    parser.add_argument(
        "--home-dir",
        default="",
        help=(
            "the worker's config home (api keys, OAuth tokens, LLM "
            "profiles, MCP servers, sessions). Sets KT_CONFIG_DIR for "
            "this worker process. Default: ~/.kohakuterrarium. Use "
            "this to give a worker its OWN set of provider credentials "
            "(important for Codex / OAuth which are process-scoped)."
        ),
    )
    parser.add_argument(
        "--session-dir",
        default="",
        help=("override where session files live; defaults to " "<home-dir>/sessions"),
    )


def add_lab_client_subparser(subparsers) -> None:
    parser = subparsers.add_parser(
        "lab-client",
        help="Run as a Lab worker (foreground process)",
    )
    _worker_options(parser)
    # Asked by a host that looks over SSH for a KT it can use.
    parser.add_argument("--about", action="store_true", help=argparse.SUPPRESS)


def add_host_alias(subparsers) -> None:
    """Register ``kt host`` as an alias for the lab-host serve flow.

    Adds the most common flags inline (so ``kt host --help`` is
    self-contained) and forwards to ``serve_cli`` with the equivalent
    Namespace.  The page is for this computer until ``--host`` opens it; the
    port of the workers, which has a token, is open to other machines.
    """
    parser = subparsers.add_parser(
        "host",
        help="Run the lab-host (alias for `kt serve start --mode lab-host --foreground`)",
        description=(
            "Start the lab-host in foreground. This is the single backend the "
            "frontend talks to; workers connect to it via `kt client` / "
            "`kt lab-client`.  For daemon-style start/stop/status, use "
            "`kt serve start/stop/status --mode lab-host` directly."
        ),
    )
    parser.add_argument(
        "--host",
        help="where the page listens (default 127.0.0.1: only this computer; "
        "0.0.0.0 opens it to others)",
    )
    parser.add_argument(
        "--port", type=int, default=8001, help="HTTP port (default 8001)"
    )
    parser.add_argument("--dev", action="store_true", help="Enable dev mode")
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    parser.add_argument(
        "--lab-bind",
        default="0.0.0.0:8100",
        help="lab WebSocket bind (default 0.0.0.0:8100)",
    )
    parser.add_argument(
        "--lab-token",
        default="",
        help="token workers must present (or KT_HOST_TOKEN; default: one the host makes)",
    )
    parser.add_argument(
        "--home-dir",
        default="",
        help="config home (default ~/.kohakuterrarium; sets KT_CONFIG_DIR)",
    )


def add_client_alias(subparsers) -> None:
    """Register ``kt client``, the short name of ``kt lab-client``."""
    parser = subparsers.add_parser(
        "client",
        help="Run a lab-client worker (alias for `kt lab-client`)",
        description=(
            "Connect to a lab-host as a worker and run the creatures it sends here. Only connects outward; opens no ports."
        ),
    )
    _worker_options(parser)


def add_join_subparser(subparsers) -> None:
    """Register ``kt join``: this computer works for a KT in another network."""
    parser = subparsers.add_parser(
        "join",
        help="Let this computer work for a KT in another network (with a code)",
        description=(
            "The other KT shows the address and the code under Settings > Machines. "
            "Its creatures then run here too, with the files and programs of this "
            "computer. Without a code: the new address of a KT this computer has "
            "joined. Without anything: which ones it has joined."
        ),
    )
    parser.add_argument(
        "address", nargs="?", default="", help="as the other KT shows it"
    )
    parser.add_argument("code", nargs="?", default="", help="good once, for 5 minutes")
    parser.add_argument(
        "--name", default="", help="name of this computer there (default: its own)"
    )
    parser.add_argument(
        "--at-login",
        action="store_true",
        help="run in the background, and join again whenever you log in to this computer",
    )
    parser.add_argument(
        "--leave", action="store_true", help="work for that KT no more (--name: which)"
    )
    parser.add_argument(
        "--home-dir",
        default="",
        help="config folder of KT (default ~/.kohakuterrarium)",
    )


def add_machine_subparser(subparsers) -> None:
    """Register ``kt machine``: servers that KT reaches with SSH alone."""
    parser = subparsers.add_parser(
        "machine",
        help="Servers that are machines of this KT over SSH: add, list, remove",
    )
    parser.add_argument(
        "--home-dir", default="", help="The folder of the settings of the server"
    )
    parser.set_defaults(machine_action="")
    actions = parser.add_subparsers(dest="machine_action")
    add = actions.add_parser(
        "add",
        help="Make a server a machine: KT logs in with your SSH, installs itself there "
        "and connects",
    )
    add.add_argument("server", help="user@server, or a name of your SSH config")
    add.add_argument(
        "--folder",
        default="",
        help="where KT goes there (default: ~/.local/share), for example on a larger disk",
    )
    again = actions.add_parser("again", help="Try to reach a server now")
    remove = actions.add_parser(
        "remove", help="Take a server away, with what KT put there"
    )
    for one in (again, remove):
        one.add_argument("name", help="its name, as `kt machine` shows it")
    remove.add_argument(
        "--keep",
        action="store_true",
        help="leave KT and its conversations at the server",
    )
    remove.add_argument(
        "--anyway",
        action="store_true",
        help="delete KT there also when what was written there last did not come over",
    )
    for one in (add, again, remove):
        # Every line that KT shows ends with it.
        one.add_argument(
            "--home-dir", default=argparse.SUPPRESS, help=argparse.SUPPRESS
        )


def add_service_subparser(subparsers) -> None:
    """Register ``kt service`` and its subcommands."""
    service = subparsers.add_parser(
        "service",
        help="Keep the lab host / a lab client running after a restart",
        description=(
            "--client: a worker that starts when you log in. "
            "Linux with sudo: install, uninstall, or inspect systemd units of the "
            "whole computer for the lab host, lab clients, or the all-in-one setup."
        ),
    )
    service_sub = service.add_subparsers(dest="service_command", required=True)

    inst = service_sub.add_parser("install", help="Install a unit or a worker")
    _add_role_flags(inst)
    inst.add_argument("--name", help=_NAME)
    inst.add_argument("--home-dir", default="", help=_SERVICE_HOME)
    inst.add_argument("--host-url", default="", help="for --client: lab WS URL")
    inst.add_argument("--host-token", default="", help="shared token")
    inst.add_argument(
        "--http-port", type=int, default=0, help="for --host / --all: HTTP port"
    )
    inst.add_argument(
        "--http-host",
        default="",
        help="for --host / --all: where the page listens (default 127.0.0.1: only "
        "this computer; 0.0.0.0 opens it to others)",
    )
    inst.add_argument("--lab-bind", default="", help="for --host / --all: lab WS bind")
    inst.add_argument(
        "--no-install",
        action="store_true",
        help="render to CWD without writing to /etc/systemd/system/",
    )

    uninst = service_sub.add_parser("uninstall", help="Stop and remove it")
    _add_role_flags(uninst)
    uninst.add_argument("--name", help=_NAME)

    status = service_sub.add_parser("status", help="Whether it is installed and runs")
    _add_role_flags(status)
    status.add_argument("--name", help=_NAME)

    join = service_sub.add_parser(
        "join", help="Join again after this computer was disconnected at the host"
    )
    join.add_argument("--name", help=_NAME)
    join.set_defaults(role="client")

    edit = service_sub.add_parser(
        "edit", help="systemctl edit (overlay); Windows, macOS: where the settings are"
    )
    _add_role_flags(edit)
    edit.add_argument("--name", help=_NAME)


def _add_role_flags(parser: argparse.ArgumentParser) -> None:
    """Add mutually exclusive host, client, and all-in-one role flags."""
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--host",
        dest="role",
        action="store_const",
        const="host",
        help="lab-host unit (kohakuterrarium-host.service)",
    )
    group.add_argument(
        "--client",
        dest="role",
        action="store_const",
        const="client",
        help="a worker (systemd: kohakuterrarium-client@<name>.service)",
    )
    group.add_argument(
        "--all",
        dest="role",
        action="store_const",
        const="all",
        help="AIO unit (kohakuterrarium-all.service)",
    )
