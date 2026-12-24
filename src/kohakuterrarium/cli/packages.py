"""CLI package management commands — list, info, install, uninstall, edit.

This module is a thin formatter around
``studio.catalog.packages``. All scan / operation logic lives there
so the HTTP API and the CLI cannot drift.
"""

import sys
from contextlib import AbstractContextManager, nullcontext
from pathlib import Path

from kohakuterrarium.cli.nearby import refs_of, tell_meant
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import facts
from kohakuterrarium.packages.locations import (
    get_package_root,
    is_local_project,
    missing_links,
    shown_name,
)
from kohakuterrarium.packages.manifest import manifest_notes
from kohakuterrarium.packages.resolve import link_missing
from kohakuterrarium.studio.catalog.packages.packages import (
    install_package_op,
    list_installed_packages,
    load_agent_info,
    normalize_package_name,
    resolve_edit_target,
    uninstall_package_op,
    update_all_packages_op,
    update_package_op,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.editor import edit_file
from kohakuterrarium.utils.template import values_of

asking = deferred("kohakuterrarium.packages.git_backend:asking")
untried_note = deferred("kohakuterrarium.packages.install:untried_note")


_KINDS = ("creatures", "terrariums")


def _git_asks() -> AbstractContextManager[None]:
    """Git may ask for a login while somebody sits at this terminal."""
    return asking() if sys.stdin.isatty() else nullcontext()


def _refused(text: object) -> None:
    print(say("Error: {error}", error=reason(text)))


def list_cli(agents_path: str = "agents") -> int:
    """List installed packages and available agents/terrariums."""
    packages = list_installed_packages()
    if packages:
        print(say("Packages"))
        for pkg in packages:
            linked = pkg["editable"] and not is_local_project(pkg["name"])
            editable_tag = f" ({say('used where it is')})" if linked else ""
            print(f"  {shown_name(pkg['name'])} v{pkg['version']}{editable_tag}")
            print(f"    {pkg['path']}")
            if pkg["description"]:
                print(f"    {pkg['description']}")
            for kind in _KINDS:
                names = ", ".join(entry["name"] for entry in pkg[kind])
                print("\n".join(facts([(say(kind), names)], "    ")), end="")
                print("\n" if names else "", end="")
            print()
        refs = [ref for pkg in packages for ref in refs_of(pkg).values()]
        if refs:
            start = "To start a creature: {command}"
            print(say(start, command=f"kt ui {refs[0]}") + "\n")
    if missing := missing_links():
        for name, folder in missing.items():
            print(reason(link_missing(name, folder)))
        print()
    if not packages and not missing:
        none = "No package is installed yet. Ready-made creatures: {command}"
        print(say(none, command="kt install @kt-biome"))
        print()

    path = Path(agents_path)
    if path.exists():
        print(say("Creatures in {folder}", folder=agents_path))
        found = False
        for agent_dir in sorted(path.iterdir()):
            if not agent_dir.is_dir():
                continue
            config_file = agent_dir / "config.yaml"
            if not config_file.exists():
                config_file = agent_dir / "config.yml"
            if config_file.exists():
                found = True
                print(f"  {agent_dir.name}")
        if not found:
            print("  " + say("none"))

    return 0


def show_agent_info_cli(agent_path: str) -> int:
    """Show agent information."""
    rc, payload = load_agent_info(agent_path)
    if rc != 0:
        _refused(payload)
        tell_meant(agent_path, "kt info")
        return rc

    info: dict = payload  # type: ignore[assignment]
    rows = [(say(key), info[key]) for key in ("description", "model")]
    print("\n".join([info["name"], *facts(rows)]))
    parts = (("tools", "tools"), ("sub-agents", "subagents"), ("plugins", "plugins"))
    for kind, key in parts:
        if info[key]:
            print(f"\n{say(kind)} ({len(info[key])})")
            print("\n".join(f"  - {entry}" for entry in info[key]))
    print(f"\n{say('files')}")
    print("\n".join(f"  - {name}" for name in info["files"]))
    return 0


def _ways_to_start(pkg_name: str) -> list[str]:
    """The commands that run the first creature and the first terrarium of a package."""
    package = next((p for p in list_installed_packages() if p["name"] == pkg_name), {})
    refs = refs_of(package)
    firsts = [package[kind][0]["name"] for kind in _KINDS if package.get(kind)]
    return [f"kt ui {refs[name]}" for name in firsts]


def _connects_models(pkg_name: str) -> bool:
    package = next((p for p in list_installed_packages() if p["name"] == pkg_name), {})
    return bool(package.get("llm_backends"))


def install_cli(
    source: str,
    editable: bool = False,
    name: str | None = None,
    no_deps: bool = False,
    ways: bool = True,
) -> int:
    """Install a creature/terrarium package; ``ways`` says how to start from it."""
    if ways:
        print(say("Installing {name}…", name=source), flush=True)
    try:
        with _git_asks():
            pkg_name = install_package_op(
                source,
                editable=editable,
                name=name,
                deps="never" if no_deps else "auto",
            )
    except Exception as e:
        _refused(e)
        return 1
    if ways:
        there = "{name} is installed; it is used where it is."
        print(say(there if editable else "{name} is installed.", name=pkg_name))
    if note := untried_note(pkg_name):
        print(reason(note))
    for note in manifest_notes(get_package_root(pkg_name)):
        print(say("Warning: {text}", text=reason(note)))
    if not ways:
        return 0
    if commands := _ways_to_start(pkg_name):
        print("\n".join([say("Start with:"), *(f"  {one}" for one in commands)]))
    elif _connects_models(pkg_name):
        print(say("Connect a model with it: {command}", command="kt setup"))
        return 0
    print(say("See what there is: {command}", command="kt list"))
    return 0


def uninstall_cli(name: str | None) -> int:
    """Remove an installed package; without a name, or for KT, say how that is removed."""
    if name and uninstall_package_op(name):
        print(say("{name} is removed.", name=name))
        return 0
    itself = name is None or name.lower() in ("kt", "kohakuterrarium")
    if not itself:
        print(say("There is no package '{name}' here.", name=name))
    if itself:
        command = "kt self-uninstall"
        print(say("To remove KohakuTerrarium itself: {command}", command=command))
        if names := [package["name"] for package in list_installed_packages()]:
            print(say("To remove a package: {command}", command="kt uninstall NAME"))
            print("\n".join(f"  {one}" for one in names))
    return 1


def update_cli(target: str | None = None, update_all: bool = False) -> int:
    """Update installed git-backed packages."""
    if update_all:
        with _git_asks():
            rc, messages, updated, skipped = update_all_packages_op()
        for msg in messages:
            _print_outcome(msg)
        counted = "{updated} updated, {skipped} left as they are."
        print(say(counted, updated=updated, skipped=skipped))
        return rc

    if not target:
        print(say(_WHICH, command="kt update --all"))
        return 1

    name = normalize_package_name(target)
    if not name:
        print(say(_WHICH, command="kt update --all"))
        return 1
    with _git_asks():
        rc, msg = update_package_op(name)
    _print_outcome(msg)
    return rc


_WHICH = "Name a package, or update all: {command}"


def _print_outcome(message: str) -> None:
    """What became of one update: a line about it, perhaps with a note below."""
    failed = values_of("Failed to update {name}: {error}", message)
    if failed:
        failed["error"] = reason(failed["error"])
        print(say("Failed to update {name}: {error}", **failed))
        return
    print("\n".join(map(reason, message.split("\n"))))


def edit_cli(target: str) -> int:
    """Open a creature/terrarium config in editor."""
    rc, payload = resolve_edit_target(target)
    if rc != 0:
        _refused(payload)
        tell_meant(target, "kt edit")
        return rc
    config_file: Path = payload  # type: ignore[assignment]
    print(say("Opening: {path}", path=config_file))
    return edit_file(config_file)
