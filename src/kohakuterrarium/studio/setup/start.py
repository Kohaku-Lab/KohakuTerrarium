"""What the first session starts with: a creature and a folder."""

import os
import sys
import tempfile
from pathlib import Path

from kohakuterrarium.packages.bundled import bundled, ensure_bundled
from kohakuterrarium.packages.locations import get_package_root, project_dir
from kohakuterrarium.studio.setup.state import SetupState
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.deferred import deferred

ensure = deferred("kohakuterrarium.packages.install:ensure")
scaffold_creature = deferred(
    "kohakuterrarium.studio.editors.creatures_crud:scaffold_creature"
)
lists_changed = deferred(
    "kohakuterrarium.studio.catalog.packages.scan:invalidate_scan_caches"
)
save_creature = deferred("kohakuterrarium.studio.editors.creatures_crud:save_creature")

STARTER_PACKAGE = "kt-biome"
READY_CREATURE = f"@{STARTER_PACKAGE}/creatures/general"
OWN_NAME = "my-creature"
OWN_CREATURE = f"@/creatures/{OWN_NAME}"
# Enough to look around in a folder, to work in it and to ask.
OWN_TOOLS = ("read", "glob", "grep", "tree", "write", "edit", "bash", "ask")


def practice_folder() -> Path:
    """The folder KT may change freely while the user learns."""
    return config_path() / "practice"


def start_folder(here: Path | None) -> Path:
    """The folder of the first session.

    ``here`` is where the user stands in a terminal. The practice folder takes
    over when there is no such place, or it is no place to work in.
    """
    if here is None or _unsuitable(here):
        return practice_folder()
    return here


def creature(state: SetupState) -> str:
    """The creature of the first session."""
    return state.creature or READY_CREATURE


def prepare_ready_made() -> str:
    """Make kt-biome available and return its first creature."""
    if not ensure_bundled(STARTER_PACKAGE):
        ensure(f"@{STARTER_PACKAGE}")
    lists_changed()
    return READY_CREATURE


def prepare_own(model: str = "") -> str:
    """Create a plain creature in the local project, unless it is there; ``model`` is
    the one it thinks with where KT has no default."""
    folder = project_dir() / "creatures"
    if not (folder / OWN_NAME).exists():
        folder.mkdir(parents=True, exist_ok=True)
        scaffold_creature(folder, OWN_NAME, None)
        tools = [{"name": name} for name in OWN_TOOLS]
        config = {"tools": tools} | ({"controller": {"llm": model}} if model else {})
        save_creature(folder, OWN_NAME, {"config": config})
        lists_changed()
    return OWN_CREATURE


def prepare_ordinary(may_install: bool = True) -> str:
    """A creature for any kind of work: that of kt-biome where it is or may come, else a plain one."""
    if get_package_root(STARTER_PACKAGE) is not None:
        return READY_CREATURE
    if may_install and ready_made_available():
        return prepare_ready_made()
    return prepare_own()


def ready_made_available() -> bool:
    """Whether kt-biome can be used without a download."""
    installed = get_package_root(STARTER_PACKAGE) is not None
    return installed or bundled(STARTER_PACKAGE) is not None


def _unsuitable(folder: Path) -> bool:
    folder = folder.resolve()
    home = Path.home().resolve()
    if folder == home or folder in home.parents or folder.parent == folder:
        return True
    if sys.platform == "win32":
        names = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData")
        system = [Path(os.environ[name]) for name in names if os.environ.get(name)]
    else:
        roots = ("/bin", "/boot", "/dev", "/etc", "/lib", "/proc", "/sbin", "/sys")
        system = [
            Path(root) for root in (*roots, "/usr", "/var", "/System", "/Library")
        ]
    if folder.is_relative_to(Path(tempfile.gettempdir()).resolve()):
        return False
    return any(folder.is_relative_to(root) for root in system)


__all__ = [
    "OWN_CREATURE",
    "READY_CREATURE",
    "STARTER_PACKAGE",
    "creature",
    "practice_folder",
    "prepare_ordinary",
    "prepare_own",
    "prepare_ready_made",
    "ready_made_available",
    "start_folder",
]
