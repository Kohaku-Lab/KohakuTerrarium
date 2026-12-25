"""Options of the commands that connect and check a model."""

from typing import Any

from kohakuterrarium.cli.parser.base import add_home_dir
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.studio.setup.known_programs import PROGRAMS
from kohakuterrarium.studio.setup.texts import LANGUAGES

SOURCES = (
    "key",
    "env",
    "server",
    "codex",
    "openrouter",
    *login_consent.SOURCES,
    *PROGRAMS,
)


def add_setup_subparser(subparsers) -> None:
    parser = subparsers.add_parser(
        "setup",
        help="Connect a model: sign in, use a key or a local server, then start",
        description="Connect a model. Asks in a terminal; with --source it asks nothing.",
    )
    parser.add_argument(
        "--source", choices=SOURCES, help="what to connect, without questions"
    )
    parser.add_argument("--provider", help="the company of the key, e.g. openai")
    parser.add_argument(
        "--key-env", metavar="NAME", help="environment variable that holds the key"
    )
    parser.add_argument("--url", help="address of a model server (--source server)")
    parser.add_argument(
        "--api",
        choices=("openai", "responses", "anthropic"),
        help="kind of API behind --url; without it, KT tells from the address",
    )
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
    add_home_dir(parser)


def add_doctor_subparser(subparsers) -> None:
    """Register the ``doctor`` subcommand on the main parser."""
    p = subparsers.add_parser(
        "doctor",
        help="Validate your setup (config dir, packages, model, creature)",
    )
    p.add_argument(
        "target",
        nargs="?",
        default=None,
        help="Also check this package, creature or recipe: a folder, or "
        "@package/creatures/name",
    )
    p.add_argument(
        "--llm",
        default=None,
        help="The model to check (default: your default model)",
    )
    p.add_argument(
        "--ping",
        action="store_true",
        help="Also ask the model one real question (it may cost a little)",
    )
    add_home_dir(p)


def add_validate(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "validate",
        help="Check a package before you share it: one line for each fault",
        description="Check a package, a creature or a recipe without a model. It need "
        "not be installed, and its code is imported. Each fault is one line, "
        "file:line: what is wrong. The exit code is 0 without faults, else 1.",
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=".",
        help="A folder, or @package/creatures/name (default: this folder)",
    )


def add_login(subparsers: Any) -> None:
    parser = subparsers.add_parser("login", help="Authenticate with a provider")
    parser.add_argument(
        "provider",
        nargs="?",
        default="",
        help="The provider, for example codex, openai, anthropic or openrouter "
        "(kt config key list shows all)",
    )
    add_device_auth(parser)
    add_home_dir(parser)


def add_device_auth(parser: Any) -> None:
    """Add the option that picks the sign-in with a code."""
    parser.add_argument(
        "--device-auth",
        action="store_true",
        help="Codex: sign in with a code on any device instead of this "
        "computer's browser",
    )


def add_model(subparsers: Any) -> None:
    parser = subparsers.add_parser("model", help="Manage LLM profiles")
    model_sub = parser.add_subparsers(dest="model_command")
    model_list_parser = model_sub.add_parser("list", help="List the models")
    model_list_parser.add_argument(
        "--all",
        dest="include_builtins",
        action="store_true",
        help="Include the models of providers without a key",
    )
    model_default_parser = model_sub.add_parser("default", help="Set default model")
    model_default_parser.add_argument(
        "name", nargs="?", help="Its name (default: show which one it is)"
    )
    model_show_parser = model_sub.add_parser("show", help="Show profile details")
    model_show_parser.add_argument("name", help="Model/profile name")
