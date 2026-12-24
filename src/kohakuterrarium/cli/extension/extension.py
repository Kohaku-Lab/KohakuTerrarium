"""CLI extension commands -- list and inspect package extension modules.

Thin formatter over :mod:`kohakuterrarium.studio.catalog.builtins` —
the read-side helpers there are the single source of truth shared
with the studio catalog routes.
"""

import argparse
from pathlib import Path

from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.cli.extension.scaffold import (
    CREATURE,
    FIRST_TASK,
    scaffold_package,
    sdk_testing_dir,
)
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.studio.catalog.builtins import (
    extension_module_types,
    get_extension_modules,
    list_extension_packages,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def extension_list_cli() -> int:
    """Show all installed extension modules (tools, plugins, presets)."""
    packages = list_extension_packages()
    if not packages:
        print("No packages installed.")
        return 0

    module_types = extension_module_types()
    found_any = False
    for pkg in packages:
        counts = {mt: len(pkg.get(mt, [])) for mt in module_types}
        if not any(counts.values()):
            continue

        found_any = True
        editable_tag = " (editable)" if pkg["editable"] else ""
        print(f"{pkg['name']} v{pkg['version']}{editable_tag}")
        if pkg.get("description"):
            print(f"  {pkg['description']}")
        for mt in module_types:
            items = pkg.get(mt, [])
            if items:
                label = mt.replace("_", " ")
                names = [(i["name"] if isinstance(i, dict) else str(i)) for i in items]
                print(f"  {label} ({len(items)}): {', '.join(names)}")
        print()

    if not found_any:
        print("No extension modules found in installed packages.")

    return 0


def extension_info_cli(name: str) -> int:
    """Show details of a specific package's extension modules."""
    packages = list_extension_packages()
    pkg_match = [p for p in packages if p["name"] == name]
    if not pkg_match:
        print(f"Package not found: {name}")
        return 1

    pkg = pkg_match[0]
    editable_tag = " (editable)" if pkg["editable"] else ""
    print(f"Package: {pkg['name']} v{pkg['version']}{editable_tag}")
    if pkg.get("description"):
        print(f"Description: {pkg['description']}")
    print(f"Path: {pkg['path']}")
    print()

    all_types = ("creatures", "terrariums", *extension_module_types())
    for module_type in all_types:
        modules = get_extension_modules(name, module_type)
        if not modules:
            continue
        label = module_type.replace("_", " ").title()
        print(f"{label} ({len(modules)}):")
        for mod in modules:
            if isinstance(mod, dict):
                mod_name = mod.get("name", "?")
                desc = mod.get("description", "")
                line = f"  - {mod_name}"
                if desc:
                    line += f": {desc}"
                if mod.get("module"):
                    line += f"  [{mod['module']}]"
                print(line)
            else:
                print(f"  - {mod}")
        print()

    return 0


def extension_new_cli(name: str, *, ui: bool = False, directory: str = ".") -> int:
    """Write a new package and say the next two commands (``--ui`` adds dashboard UI)."""
    try:
        written = scaffold_package(name, Path(directory), ui=ui)
    except (ValueError, FileExistsError) as e:
        print(say("Error: {error}", error=reason(e)))
        return 1
    root = Path(directory) / name
    print(
        say("{folder} is there, with {count} files.", folder=root, count=len(written))
    )
    if ui and not sdk_testing_dir().is_dir():
        print("Note: the SDK test double was not found (frontend not built);")
        print("      ui/test/kt-sdk/ is empty.")
    folder = str(root) if root.is_absolute() else f"./{root.as_posix()}"
    folder = f'"{folder}"' if " " in folder else folder
    talk = f'kt run @{name}/creatures/{CREATURE} --task "{FIRST_TASK}"'
    commands = [f"kt install -e {folder}", "kt serve" if ui else talk]
    print(say("Install it, then start:"))
    print("\n".join(f"  {command}" for command in commands))
    return 0


def extension_cli(args: argparse.Namespace) -> int:
    """Run ``kt extension``; without an action, print its help."""
    match args.extension_command:
        case "list":
            return extension_list_cli()
        case "info":
            return extension_info_cli(args.name)
        case "new":
            return extension_new_cli(args.name, ui=args.ui, directory=args.dir)
    build_parser("extension").parse_args(["extension", "--help"])
    return 0
