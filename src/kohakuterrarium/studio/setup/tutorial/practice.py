"""The practice folder: a few files to work on and the two creatures of the tutorial."""

import shutil
from pathlib import Path

import yaml

from kohakuterrarium.llm.demo.profile import demo_selector
from kohakuterrarium.llm.demo.script import script
from kohakuterrarium.studio.setup.start import practice_folder

GUIDE, REVIEWER = "guide", "reviewer"

_SOURCE = Path(__file__).parent / "creatures"
_OWN = ".tutorial"


def creature_folder(name: str) -> Path:
    """Where the creature ``name`` of the tutorial lives."""
    return practice_folder() / _OWN / name


def prepare(lang: str, *, demo: bool) -> Path:
    """Put the practice files and creatures in place; returns the folder.

    Files the user changed are put back. In demo mode the creatures play the
    script in ``lang``, else they use the default model.
    """
    folder = practice_folder()
    words = script(lang)
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in words.files.items():
        (folder / name).write_text(content, encoding="utf-8")
    (folder / words.list_file).unlink(missing_ok=True)
    for name in (GUIDE, REVIEWER):
        home = creature_folder(name)
        shutil.copytree(_SOURCE / name, home, dirs_exist_ok=True)
        config = home / "config.yaml"
        data = yaml.safe_load(config.read_text(encoding="utf-8"))
        if demo:
            data["controller"] = {"llm": demo_selector(lang)}
        text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
        config.write_text(text, encoding="utf-8")
    return folder


def remove() -> None:
    """Delete the practice folder with everything in it."""
    folder = practice_folder()
    if folder.is_dir():
        shutil.rmtree(folder)


__all__ = [
    "GUIDE",
    "REVIEWER",
    "creature_folder",
    "practice_folder",
    "prepare",
    "remove",
]
