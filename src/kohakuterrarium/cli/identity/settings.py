"""CLI generic config — show/path/edit for KohakuTerrarium config files."""

from pathlib import Path

from kohakuterrarium.cli.editor import edit_file
from kohakuterrarium.cli.words import say
from kohakuterrarium.studio.identity.settings import config_paths


def show_cli() -> int:
    """Print all configuration file paths."""
    print(say("Where KT keeps its settings"))
    for name, path in config_paths().items():
        print(f"  {name:<12} {path}")
    return 0


def path_cli(name: str | None) -> int:
    """Print one named configuration path."""
    if not name:
        return show_cli()
    if path := _path_of(name):
        print(path)
    return 0 if path else 1


def edit_cli(name: str | None) -> int:
    """Open one named configuration file in the editor."""
    path = _path_of(name or "llm_profiles")
    if path is None:
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=True)
    return edit_file(path)


def _path_of(name: str) -> Path | None:
    """The file called ``name``; None after saying which there are."""
    paths = config_paths()
    if name not in paths:
        unknown = "There is no settings file '{name}'. There are: {names}"
        print(say(unknown, name=name, names=", ".join(paths)))
    return paths.get(name)
