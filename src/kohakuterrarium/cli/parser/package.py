"""Options of the commands about installed packages."""

from typing import Any


def add_list(subparsers: Any) -> None:
    parser = subparsers.add_parser("list", help="List available creatures")
    parser.add_argument(
        "--path",
        default="agents",
        help="A folder with creatures of your own",
    )


def add_info(subparsers: Any) -> None:
    parser = subparsers.add_parser("info", help="Show creature info")
    parser.add_argument(
        "agent_path",
        help="A creature folder, or @package/creatures/name",
    )


def add_install(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "install", help="Install a creature/terrarium package"
    )
    parser.add_argument(
        "source",
        help=(
            "@name from the marketplace (also @name@version, @source/name), "
            "a git address, or a folder"
        ),
    )
    parser.add_argument(
        "-e",
        "--editable",
        action="store_true",
        help="Use the folder where it is instead of a copy",
    )
    parser.add_argument("--name", default=None, help="Use this name for the package")
    parser.add_argument(
        "--no-deps",
        action="store_true",
        help="Leave out the Python packages it needs",
    )


def add_uninstall(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "uninstall",
        help="Remove an installed package (KT itself: kt self-uninstall)",
    )
    parser.add_argument("name", nargs="?", default=None, help="Name of the package")


def add_update(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "update", help="Update installed package repositories"
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=None,
        help="Name of the package",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Update all that came from git",
    )


def add_edit(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "edit", help="Open a creature/terrarium config in editor"
    )
    parser.add_argument(
        "target",
        help="@package/creatures/name or @package/terrariums/name",
    )


def add_extension(subparsers: Any) -> None:
    parser = subparsers.add_parser("extension", help="Manage package extension modules")
    ext_sub = parser.add_subparsers(dest="extension_command")
    ext_sub.add_parser("list", help="List all installed extension modules")
    ext_info_parser = ext_sub.add_parser(
        "info", help="Show details of a specific package"
    )
    ext_info_parser.add_argument("name", help="Package name")
    ext_new_parser = ext_sub.add_parser(
        "new", help="Make a small package that works, to change into your own"
    )
    ext_new_parser.add_argument("name", help="Package name")
    ext_new_parser.add_argument(
        "--ui", action="store_true", help="Include dashboard UI (settings + panel)"
    )
    ext_new_parser.add_argument("--dir", default=".", help="Parent directory")


def add_marketplace(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "marketplace",
        help="Browse + manage TerrariumMarket sources (kt install @<name> uses these)",
    )
    mp_sub = parser.add_subparsers(dest="marketplace_command")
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
