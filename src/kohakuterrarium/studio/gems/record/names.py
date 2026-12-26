"""The present names of Gems that were called otherwise before."""

from pathlib import Path

from kohakuterrarium.studio.gems.record.folder import load_gem
from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.saved import GEM_FILE, gems_folder, saved_gems
from kohakuterrarium.utils.file.look import stat_of

# Each file of a Gems as it was when it was last read.
_read: dict[Path, tuple[tuple, Gem | None]] = {}


def _known(folder: Path) -> Gem | None:
    found = stat_of(folder / GEM_FILE)
    state = (found.st_mtime_ns, found.st_size) if found else ()
    if folder not in _read or _read[folder][0] != state:
        _read[folder] = state, load_gem(folder)
    return _read[folder][1]


def names_now(session_dir: str | Path) -> dict[str, str]:
    """The present name by each former one, for the Gems beside ``session_dir``.

    A name that some Gems has now means that one. Requires blocking.
    """
    folders = saved_gems(gems_folder(Path(session_dir)))
    gems = [gem for gem in map(_known, folders) if gem is not None]
    former = {name: gem.name for gem in gems for name in gem.state.former_names}
    return {
        name: now for name, now in former.items() if name not in {g.name for g in gems}
    }


__all__ = ["names_now"]
