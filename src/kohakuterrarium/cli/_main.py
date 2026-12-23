"""KohakuTerrarium CLI — command dispatch and argument parsing.

Importing this package also imports :mod:`kohakuterrarium.studio` for
its side effect of registering studio-supplied hooks the terrarium
group tools call into (session-store auto-attach, name propagation,
spawnable creature catalog). Without this, ``kt run`` solo mode would
boot with an empty spawnable list and no persistence on tool-spawned
workers.
"""

import argparse
import sys

import kohakuterrarium.studio  # noqa: F401 — registers terrarium.group_hooks
from kohakuterrarium.cli._aliases import (
    add_client_alias,
    add_host_alias,
    dispatch_client_alias,
    dispatch_host_alias,
)
from kohakuterrarium.cli.admin.admin import add_admin_subparser, admin_cli
from kohakuterrarium.cli.auth import login_cli
from kohakuterrarium.cli.config.config import add_config_subparser, config_cli
from kohakuterrarium.cli.doctor import add_doctor_subparser, dispatch_doctor
from kohakuterrarium.cli.entry.cli import main as cli_door
from kohakuterrarium.cli.entry.tui import main as tui_door
from kohakuterrarium.cli.entry.ui import main as ui_door
from kohakuterrarium.cli.drive import add_drive_subparser, drive_cli
from kohakuterrarium.cli.extension.extension import (
    extension_info_cli,
    extension_list_cli,
    extension_new_cli,
)
from kohakuterrarium.cli.identity.mcp import list_for_agent_cli as mcp_list_cli
from kohakuterrarium.cli.identity.mcp import logout_cli
from kohakuterrarium.cli.lab_client import add_lab_client_subparser, lab_client_cli
from kohakuterrarium.cli.marketplace import marketplace_cli
from kohakuterrarium.cli.mcp.serve import add_mcp_serve_subparser, mcp_serve_cli
from kohakuterrarium.cli.memory import embedding_cli, search_cli, rebuild_memory_cli
from kohakuterrarium.cli.model import model_cli
from kohakuterrarium.cli.packages import (
    edit_cli,
    install_cli,
    list_cli,
    show_agent_info_cli,
    uninstall_cli,
    update_cli,
)
from kohakuterrarium.cli.resume import resume_cli
from kohakuterrarium.terrarium.engine.cli.ktui_support import take_next_session
from kohakuterrarium.cli.run import TASK_BACKGROUND_WAIT, run_agent_cli
from kohakuterrarium.cli.select.args import add_attach_args, add_missing_images_arg
from kohakuterrarium.terrarium.engine.cli.ktui_support import ktui_unavailable
from kohakuterrarium.cli.self_uninstall import (
    add_self_uninstall_subparser,
    self_uninstall_cli,
)
from kohakuterrarium.cli.self_update import add_self_update_subparser, self_update_cli
from kohakuterrarium.cli.open_in_app import add_open_subparser, open_dispatch
from kohakuterrarium.cli.setup.command import add_setup_subparser, setup_cli
from kohakuterrarium.cli.shims import add_shims_subparser, shims_cli
from kohakuterrarium.cli.serve import add_serve_subparser, serve_cli
from kohakuterrarium.cli.service import add_service_subparser, service_cli
from kohakuterrarium.cli.version import format_version_report
from kohakuterrarium.session.memory.blocks import BLOCK_TYPES
from kohakuterrarium.serving.desktop.desktop import launch_desktop_app
from kohakuterrarium.serving.web import run_web_server
from kohakuterrarium.utils.fd_limit import raise_fd_limit
from kohakuterrarium.utils.logging import configure_utf8_stdio
from kohakuterrarium.utils.startup_trace import mark as mark_startup


def _wait_seconds(text: str) -> float:
    """A number of seconds from 0 up, ``inf`` included."""
    seconds = float(text)
    if not seconds >= 0:
        raise argparse.ArgumentTypeError(f"{text} is not 0 or more seconds")
    return seconds


def _build_parser() -> argparse.ArgumentParser:
    """Build and return the CLI argument parser with all subcommands."""
    parser = argparse.ArgumentParser(
        prog="kt",
        description="KohakuTerrarium - Universal Agent Framework",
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
    subparsers = parser.add_subparsers(dest="command", help="Commands")

    run_parser = subparsers.add_parser("run", help="Run an agent")
    run_parser.add_argument(
        "agent_path",
        help="Path to agent config folder (e.g., agents/swe-agent)",
    )
    run_parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level",
    )
    run_parser.add_argument(
        "--log-stderr",
        choices=["auto", "on", "off"],
        default="auto",
        help=(
            "Mirror logs to stderr. auto=on when I/O is not cli/tui "
            "(custom, package, stdout, plain), off=never, on=always"
        ),
    )
    session_group = run_parser.add_mutually_exclusive_group()
    session_group.add_argument(
        "--session",
        nargs="?",
        const="__auto__",
        default="__auto__",
        help="Session file path (default: auto in ~/.kohakuterrarium/sessions/). Use --no-session to disable.",
    )
    session_group.add_argument(
        "--no-session",
        action="store_true",
        help="Disable session persistence",
    )
    run_parser.add_argument(
        "--llm",
        default=None,
        help=(
            "Override LLM profile "
            "(e.g., codex/gpt-6-sol, gemini, anthropic/claude-sonnet-5.6)"
        ),
    )
    run_parser.add_argument(
        "--mode",
        choices=["cli", "plain", "tui", "ktui", "none"],
        default=None,
        help=(
            "Input/output mode. ``cli`` = rich inline prompt-toolkit "
            "Application, ``tui`` = full-screen Textual app, "
            "``ktui`` = the kohakutui front end (inline / hybrid / "
            "full screen, remembered in ktui.json), "
            "``plain`` = dumb stdout/stdin, ``none`` = headless: don't "
            "mount any user-facing IO shell, let the creature drive "
            "itself via its configured input/output modules (Discord "
            "bot, webhook listener, etc.). When omitted, the choice "
            "is auto-derived from the creature config's ``input.type`` "
            "— ``cli`` / ``tui`` get the matching shell, anything "
            "else (custom / package / none) runs headless."
        ),
    )
    task_group = run_parser.add_mutually_exclusive_group()
    task_group.add_argument(
        "--task",
        default=None,
        help=(
            "Run the creature on this input and exit once its background jobs "
            "have reported back. The reply is printed to stdout, logs and "
            "notes to stderr. Exit code: 0 done, 1 the run failed, 124 timed "
            "out, 130 interrupted."
        ),
    )
    task_group.add_argument(
        "--task-file",
        default=None,
        metavar="PATH",
        help="Like --task, reading the input from PATH (``-`` = stdin).",
    )
    run_parser.add_argument(
        "--task-foreground",
        action="store_true",
        help=(
            "Run every tool and sub-agent call of the task in the foreground; "
            "the model is not offered background execution."
        ),
    )
    run_parser.add_argument(
        "--task-timeout",
        type=float,
        default=None,
        metavar="SECONDS",
        help="Give up on the task after this long (default: no limit).",
    )
    run_parser.add_argument(
        "--task-background-wait",
        type=_wait_seconds,
        default=TASK_BACKGROUND_WAIT,
        metavar="SECONDS",
        help=(
            "Give up when only background jobs have been running for this "
            f"long (default: {TASK_BACKGROUND_WAIT:g}; 0 = exit after the first "
            "turn, inf = no limit)."
        ),
    )
    run_parser.add_argument(
        "--add",
        action="append",
        default=[],
        metavar="CONFIG",
        dest="add_creatures",
        help=(
            "Spawn an additional creature into the same graph at startup. "
            "Accepts a path or ``@pkg/creatures/<name>`` reference. May be "
            "repeated to assemble an ad-hoc team without writing a recipe. "
            "The added creatures are privileged, like the first."
        ),
    )
    run_parser.add_argument(
        "--channel",
        action="append",
        default=[],
        metavar="NAME",
        dest="add_channels",
        help=(
            "Create a shared channel and wire every creature in the graph "
            "as both listener and sender. May be repeated. Combined with "
            "``--add`` this lets you compose a multi-creature graph from "
            "the command line, e.g. ``kt run general --add critic "
            "--channel reviews``."
        ),
    )

    # The terminal front doors, as ``kt <name>``: their own parsers read the rest
    for name, about in (
        ("ui", "ktui: the launcher, or start / resume / attach (same as kt-ui)"),
        ("cli", "ktui inline or hybrid (same as kt-cli)"),
        ("tui", "ktui full screen (same as kt-tui)"),
    ):
        door = subparsers.add_parser(name, help=about, add_help=False)
        door.add_argument("argv", nargs=argparse.REMAINDER)

    add_shims_subparser(subparsers)
    add_open_subparser(subparsers)
    add_mcp_serve_subparser(subparsers)

    list_parser = subparsers.add_parser("list", help="List available agents")
    list_parser.add_argument(
        "--path",
        default="agents",
        help="Path to agents directory",
    )

    info_parser = subparsers.add_parser("info", help="Show agent info")
    info_parser.add_argument(
        "agent_path",
        help="Path to agent config folder",
    )

    resume_parser = subparsers.add_parser(
        "resume", help="Resume a session (by name, path, or list recent)"
    )
    resume_parser.add_argument(
        "session",
        nargs="?",
        default=None,
        help="Session name/prefix, full path, or omit to list recent sessions",
    )
    resume_parser.add_argument("--pwd", help="Override working directory")
    add_missing_images_arg(resume_parser)
    resume_parser.add_argument(
        "--last",
        action="store_true",
        help="Resume the most recent session",
    )
    resume_parser.add_argument(
        "--mode",
        choices=["cli", "plain", "tui", "ktui"],
        default=None,
        help=(
            "Input/output surface. cli/plain=rich inline CLI, "
            "tui=full-screen Textual app, ktui=kohakutui front end. Omit for the default "
            "full-screen TUI."
        ),
    )
    resume_parser.add_argument(
        "--llm",
        default=None,
        help=(
            "Override LLM profile "
            "(e.g., codex/gpt-6-sol, gemini, anthropic/claude-sonnet-5.6)"
        ),
    )
    resume_parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    resume_parser.add_argument(
        "--log-stderr",
        choices=["auto", "on", "off"],
        default="auto",
        help=(
            "Mirror logs to stderr. auto=on when I/O is not cli/tui "
            "(custom, package, stdout, plain), off=never, on=always"
        ),
    )

    add_setup_subparser(subparsers)
    add_doctor_subparser(subparsers)

    attach_parser = subparsers.add_parser(
        "attach",
        help="Open a session running in a KT server (kt serve / kt web) in ktui",
    )
    add_attach_args(attach_parser)
    attach_parser.add_argument(
        "--mode",
        choices=["inline", "hybrid", "fullscreen"],
        default=None,
        help="ktui renderer for this run (default: the remembered one)",
    )

    login_parser = subparsers.add_parser("login", help="Authenticate with a provider")
    login_parser.add_argument(
        "provider",
        help="Provider name, e.g. codex, openai, anthropic, openrouter "
        "('kt config key list' shows all)",
    )

    install_parser = subparsers.add_parser(
        "install", help="Install a creature/terrarium package"
    )
    install_parser.add_argument(
        "source",
        help=(
            "Marketplace spec (@name, @name@version, @source/name), git URL, "
            "or local path"
        ),
    )
    install_parser.add_argument(
        "-e",
        "--editable",
        action="store_true",
        help="Install as editable (symlink, like pip -e)",
    )
    install_parser.add_argument("--name", default=None, help="Override package name")
    install_parser.add_argument(
        "--no-deps",
        action="store_true",
        help="Skip installing the package's declared Python dependencies",
    )

    uninstall_parser = subparsers.add_parser(
        "uninstall", help="Remove an installed package"
    )
    uninstall_parser.add_argument("name", help="Package name to remove")

    update_parser = subparsers.add_parser(
        "update", help="Update installed package repositories"
    )
    update_parser.add_argument(
        "target",
        nargs="?",
        default=None,
        help="Package name or @package reference",
    )
    update_parser.add_argument(
        "--all",
        action="store_true",
        help="Update all installed git-backed packages",
    )

    edit_parser = subparsers.add_parser(
        "edit", help="Open a creature/terrarium config in editor"
    )
    edit_parser.add_argument(
        "target",
        help="@package/creatures/name or @package/terrariums/name",
    )

    embed_parser = subparsers.add_parser(
        "embedding", help="Build embeddings for a session (offline indexing)"
    )
    embed_parser.add_argument("session", help="Session name/prefix or path")
    embed_parser.add_argument(
        "--provider",
        choices=["auto", "model2vec", "sentence-transformer", "api"],
        default="auto",
        help="Embedding provider (default: auto, prefers jina v5 nano)",
    )
    embed_parser.add_argument(
        "--model", default=None, help="Model name (default: provider-dependent)"
    )
    embed_parser.add_argument(
        "--dimensions", type=int, default=None, help="Embedding dimensions (Matryoshka)"
    )

    memory_parser = subparsers.add_parser(
        "memory", help="Maintain the current Session memory index"
    )
    memory_sub = memory_parser.add_subparsers(dest="memory_command", required=True)
    rebuild_parser = memory_sub.add_parser(
        "rebuild", help="Rebuild a Session's derived search index safely"
    )
    rebuild_parser.add_argument("session", help="Session path or name/prefix")
    rebuild_parser.add_argument(
        "--vectors",
        choices=["auto", "drop", "rebuild"],
        default="auto",
        help="Vector treatment: prompt when needed, drop old vectors, or re-embed",
    )
    rebuild_parser.add_argument(
        "--provider",
        choices=["auto", "model2vec", "sentence-transformer", "api"],
        default=None,
        help="Vector rebuild provider (default: saved provider)",
    )
    rebuild_parser.add_argument("--model", default=None)
    rebuild_parser.add_argument("--dimensions", type=int, default=None)
    rebuild_parser.add_argument(
        "--dry-run", action="store_true", help="Inspect the plan without changes"
    )

    search_parser = subparsers.add_parser("search", help="Search a session's history")
    search_parser.add_argument("session", help="Session name/prefix or path")
    search_parser.add_argument("query", help="Search query")
    search_parser.add_argument(
        "--mode",
        choices=["fts", "semantic", "hybrid", "auto"],
        default="auto",
        help="Search mode (default: auto)",
    )
    search_parser.add_argument("--agent", default=None, help="Filter by agent name")
    search_parser.add_argument(
        "--type",
        action="append",
        choices=BLOCK_TYPES,
        default=None,
        help="Only events of this type (repeatable)",
    )
    search_parser.add_argument("--tool", default=None, help="Only events of this tool")
    search_parser.add_argument(
        "-k", type=int, default=10, help="Max results (default: 10)"
    )

    web_parser = subparsers.add_parser(
        "web", help="Serve web UI + API (single process)"
    )
    web_parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host (default: 127.0.0.1, use 0.0.0.0 for LAN)",
    )
    web_parser.add_argument(
        "--port",
        type=int,
        default=8001,
        help="Bind port (auto-increments if busy)",
    )
    web_parser.add_argument(
        "--dev",
        action="store_true",
        help="API-only mode (run vite dev server separately)",
    )
    web_parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level",
    )

    app_parser = subparsers.add_parser(
        "app", help="Launch native desktop UI (requires pywebview)"
    )
    app_parser.add_argument(
        "--port", type=int, default=8001, help="Internal server port"
    )
    app_parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level",
    )

    model_parser = subparsers.add_parser("model", help="Manage LLM profiles")
    model_sub = model_parser.add_subparsers(dest="model_command")
    model_sub.add_parser("list", help="List all profiles and presets")
    model_default_parser = model_sub.add_parser("default", help="Set default model")
    model_default_parser.add_argument("name", help="Model/profile name")
    model_show_parser = model_sub.add_parser("show", help="Show profile details")
    model_show_parser.add_argument("name", help="Model/profile name")

    ext_parser = subparsers.add_parser(
        "extension", help="Manage package extension modules"
    )
    ext_sub = ext_parser.add_subparsers(dest="extension_command")
    ext_sub.add_parser("list", help="List all installed extension modules")
    ext_info_parser = ext_sub.add_parser(
        "info", help="Show details of a specific package"
    )
    ext_info_parser.add_argument("name", help="Package name")
    ext_new_parser = ext_sub.add_parser("new", help="Scaffold a new package")
    ext_new_parser.add_argument("name", help="Package name")
    ext_new_parser.add_argument(
        "--ui", action="store_true", help="Include dashboard UI (settings + panel)"
    )
    ext_new_parser.add_argument("--dir", default=".", help="Parent directory")

    # Marketplace browsing and installation share the same configured sources.
    mp_parser = subparsers.add_parser(
        "marketplace",
        help="Browse + manage TerrariumMarket sources (kt install @<name> uses these)",
    )
    mp_sub = mp_parser.add_subparsers(dest="marketplace_command")
    mp_sub.add_parser("list", help="List configured marketplace sources")
    mp_add_parser = mp_sub.add_parser("add", help="Add a marketplace source URL")
    mp_add_parser.add_argument("url", help="https URL to a registry.yaml")
    mp_add_parser.add_argument(
        "--alias", default=None, help="Short name for the source (default: URL)"
    )
    mp_remove_parser = mp_sub.add_parser(
        "remove", help="Remove a marketplace source by URL or alias"
    )
    mp_remove_parser.add_argument("target", help="URL or alias of the source")
    mp_sub.add_parser("reset", help="Restore the built-in default source list")
    mp_sub.add_parser("refresh", help="Force cache bust + re-fetch every source")
    mp_search_parser = mp_sub.add_parser(
        "search", help="Search packages across configured sources"
    )
    mp_search_parser.add_argument(
        "query",
        nargs="?",
        default="",
        help="Substring matched against name + description",
    )
    mp_search_parser.add_argument("--tag", default=None, help="Filter by tag")
    mp_search_parser.add_argument("--author", default=None, help="Filter by author")
    mp_search_parser.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON"
    )
    mp_info_parser = mp_sub.add_parser(
        "info", help="Show full detail for a marketplace entry"
    )
    mp_info_parser.add_argument(
        "spec",
        help="@name, @name@version, or @source/name (the leading @ is optional)",
    )

    mcp_parser = subparsers.add_parser("mcp", help="MCP server management")
    mcp_sub = mcp_parser.add_subparsers(dest="mcp_command")
    mcp_logout_parser = mcp_sub.add_parser(
        "logout", help="Clear local MCP OAuth credentials"
    )
    mcp_logout_parser.add_argument("name", help="MCP server name")
    mcp_logout_parser.add_argument(
        "--agent", default=None, help="Agent config instead of global registry"
    )
    mcp_list_parser = mcp_sub.add_parser(
        "list", help="List MCP servers from agent config"
    )
    mcp_list_parser.add_argument(
        "--agent", required=True, help="Path to agent config folder"
    )

    add_drive_subparser(subparsers)

    add_config_subparser(subparsers)

    add_serve_subparser(subparsers)

    add_lab_client_subparser(subparsers)

    # Deployment aliases keep operator commands aligned with service and image names.
    add_host_alias(subparsers)
    add_client_alias(subparsers)

    add_service_subparser(subparsers)

    # Administrative commands operate on local state without requiring a server.
    add_admin_subparser(subparsers)

    add_self_update_subparser(subparsers)
    add_self_uninstall_subparser(subparsers)

    internal_serve_parser = subparsers.add_parser(
        "__run-server", help=argparse.SUPPRESS
    )
    internal_serve_parser.add_argument("--host", default="127.0.0.1")
    internal_serve_parser.add_argument("--port", type=int, default=8001)
    internal_serve_parser.add_argument("--dev", action="store_true")
    internal_serve_parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    internal_serve_parser.add_argument("--state-path", default=None)
    internal_serve_parser.add_argument(
        "--mode",
        choices=["standalone", "lab-host"],
        default="standalone",
    )
    internal_serve_parser.add_argument("--lab-bind", default=None)
    internal_serve_parser.add_argument("--lab-token", default=None)
    internal_serve_parser.add_argument("--idle-exit", type=float, default=None)

    return parser


def _task_input(args: argparse.Namespace) -> str | None:
    """The ``--task`` / ``--task-file`` text, or ``None`` for an ordinary run."""
    path = getattr(args, "task_file", None)
    if path is None:
        return getattr(args, "task", None)
    if path == "-":
        return sys.stdin.read()
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def _dispatch_run(args: argparse.Namespace) -> int:
    """Handle the 'run' command.

    ``@pkg/...`` agent paths pass through verbatim — the config-loading
    chokepoint (``load_agent_config`` / ``load_terrarium_config``)
    resolves package references for every entry point.
    """
    agent_path = args.agent_path
    session = None if args.no_session else args.session
    extra_creatures = list(getattr(args, "add_creatures", None) or [])
    try:
        task = _task_input(args)
    except OSError as exc:
        print(f"Error: cannot read the task: {exc}", file=sys.stderr)
        return 2
    code = run_agent_cli(
        agent_path,
        args.log_level,
        session=session,
        io_mode=args.mode,
        llm=args.llm,
        log_stderr=args.log_stderr,
        extra_creatures=extra_creatures,
        extra_channels=list(getattr(args, "add_channels", None) or []),
        task=task,
        task_timeout=getattr(args, "task_timeout", None),
        task_background_wait=args.task_background_wait,
        task_foreground=bool(getattr(args, "task_foreground", False)),
    )
    # ktui's /resume picked a session to continue with
    following = take_next_session()
    if following:
        return resume_cli(
            following,
            None,
            args.log_level,
            io_mode=args.mode,
            llm=args.llm,
            log_stderr=args.log_stderr,
        )
    return code


def _dispatch_attach(args: argparse.Namespace) -> int:
    """Handle 'attach': ktui on a session running in a KT server."""
    if reason := ktui_unavailable():
        print(reason, file=sys.stderr)
        return 1
    # kohakutui is optional: imported only once it is known to be installed
    from kohakuterrarium.terrarium.engine.cli.ktui_remote import attach_cli

    return attach_cli(args.session, args.url, args.creature, args.mode)


def _dispatch_resume(args: argparse.Namespace) -> int:
    """Handle the 'resume' command."""
    return resume_cli(
        args.session,
        args.pwd,
        args.log_level,
        last=args.last,
        io_mode=args.mode,
        llm=args.llm,
        log_stderr=args.log_stderr,
        missing_images=args.missing_images,
    )


def _dispatch_embedding(args: argparse.Namespace) -> int:
    """Handle the 'embedding' command."""
    return embedding_cli(args.session, args.provider, args.model, args.dimensions)


def _dispatch_memory(args: argparse.Namespace) -> int:
    """Run explicit Session-wide derived memory maintenance."""
    return rebuild_memory_cli(
        args.session,
        vectors=args.vectors,
        provider=args.provider,
        model=args.model,
        dimensions=args.dimensions,
        dry_run=args.dry_run,
    )


def _dispatch_search(args: argparse.Namespace) -> int:
    """Handle the 'search' command."""
    return search_cli(
        args.session, args.query, args.mode, args.agent, args.k, args.type, args.tool
    )


def _dispatch_web(args: argparse.Namespace) -> int:
    """Handle the 'web' command."""
    run_web_server(
        host=args.host,
        port=args.port,
        dev=args.dev,
        log_level=args.log_level,
    )
    return 0


def _dispatch_app(args: argparse.Namespace) -> int:
    """Handle the 'app' command."""
    launch_desktop_app(port=args.port, log_level=args.log_level)
    return 0


def _dispatch_extension(args: argparse.Namespace) -> int:
    """Handle the 'extension' command group."""
    sub = getattr(args, "extension_command", None)
    if sub == "list":
        return extension_list_cli()
    elif sub == "info":
        return extension_info_cli(args.name)
    elif sub == "new":
        return extension_new_cli(args.name, ui=args.ui, directory=args.dir)
    else:
        parser = _build_parser()
        parser.parse_args(["extension", "--help"])
        return 0


def _dispatch_mcp(args: argparse.Namespace) -> int:
    """Handle the 'mcp' command group."""
    sub = getattr(args, "mcp_command", None)
    if sub == "list":
        return mcp_list_cli(args.agent)
    if sub == "logout":
        return logout_cli(args.name, args.agent)
    parser = _build_parser()
    parser.parse_args(["mcp", "--help"])
    return 0


# Commands whose questions may meet Ctrl-C or a closed standard input.
PROMPTING_COMMANDS = frozenset({"admin", "config", "login", "memory", "service"})

COMMANDS: dict[str, callable] = {
    "run": _dispatch_run,
    # (``kt ui|cli|tui`` normally take the fast path in ``cli/__init__.py``)
    "ui": lambda args: ui_door(args.argv),
    "cli": lambda args: cli_door(args.argv),
    "tui": lambda args: tui_door(args.argv),
    "shims": shims_cli,
    "open": open_dispatch,
    "resume": _dispatch_resume,
    "doctor": dispatch_doctor,
    "list": lambda args: list_cli(args.path),
    "info": lambda args: show_agent_info_cli(args.agent_path),
    "login": lambda args: login_cli(args.provider),
    "attach": _dispatch_attach,
    "install": lambda args: install_cli(
        args.source, args.editable, args.name, args.no_deps
    ),
    "uninstall": lambda args: uninstall_cli(args.name),
    "update": lambda args: update_cli(args.target, args.all),
    "edit": lambda args: edit_cli(args.target),
    "embedding": _dispatch_embedding,
    "memory": _dispatch_memory,
    "search": _dispatch_search,
    "web": _dispatch_web,
    "app": _dispatch_app,
    "model": lambda args: model_cli(args),
    "drive": drive_cli,
    "config": lambda args: config_cli(args),
    "serve": lambda args: serve_cli(args),
    "__run-server": lambda args: serve_cli(
        argparse.Namespace(
            serve_command="__run-server",
            host=args.host,
            port=args.port,
            dev=args.dev,
            log_level=args.log_level,
            state_path=args.state_path,
            mode=getattr(args, "mode", "standalone"),
            lab_bind=getattr(args, "lab_bind", None),
            lab_token=getattr(args, "lab_token", None),
            idle_exit=getattr(args, "idle_exit", None),
        )
    ),
    "lab-client": lab_client_cli,
    "host": dispatch_host_alias,
    "client": dispatch_client_alias,
    "service": service_cli,
    "setup": setup_cli,
    "self-update": self_update_cli,
    "self-uninstall": self_uninstall_cli,
    "extension": _dispatch_extension,
    "mcp": _dispatch_mcp,
    "mcp-serve": mcp_serve_cli,
    "marketplace": marketplace_cli,
    "admin": admin_cli,
}


def main() -> int:
    """Main CLI entry point."""
    configure_utf8_stdio(log=False)
    raise_fd_limit()
    parser = _build_parser()
    args = parser.parse_args()
    mark_startup("parser_ready", surface="cli")

    if args.version:
        mark_startup("dispatch_selected", surface="cli", command="version")
        print(format_version_report(verbose=args.verbose))
        return 0

    # No command given: launch desktop app (used by Briefcase and double-click)
    if not args.command:
        mark_startup("dispatch_selected", surface="desktop", command="desktop")
        launch_desktop_app(log_level="INFO")
        return 0

    handler = COMMANDS.get(args.command)
    if handler:
        mark_startup("dispatch_selected", surface=args.command, command=args.command)
        try:
            return handler(args)
        except (EOFError, KeyboardInterrupt):
            if args.command not in PROMPTING_COMMANDS:
                raise
            print("\nCancelled: no answer was given.", file=sys.stderr)
            return 1

    parser.print_help()
    return 0
