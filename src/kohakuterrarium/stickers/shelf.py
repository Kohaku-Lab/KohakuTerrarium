"""Every sticker of this KT: the packs in its home folder and those of installed packages."""

from functools import lru_cache
from pathlib import Path

from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.packages.slots.slots import iter_package_sticker_entries
from kohakuterrarium.packages.walk import packages_fingerprint
from kohakuterrarium.stickers.match import Finder
from kohakuterrarium.stickers.pack import PACK_FILE, Pack, Sticker, read_pack, token
from kohakuterrarium.utils.config_dir import config_path


class Shelf:
    """The packs as they are now. Of two stickers with the same words the first one counts."""

    def __init__(self, packs: list[Pack]) -> None:
        self.packs = packs
        self.stickers = {one.key: one for pack in packs for one in pack.stickers}
        self._by_token: dict[str, Sticker] = {}
        for one in self.stickers.values():
            for says in one.says.values():
                self._by_token.setdefault(token(says), one)
        self._finder = Finder(list(self.stickers.values()))

    def __bool__(self) -> bool:
        return bool(self.stickers)

    def named(self, text: str) -> Sticker | None:
        """The sticker whose token is ``text``."""
        return self._by_token.get(text)

    def fitting(self, words: str, look: str = "") -> Sticker | None:
        """The sticker that fits ``words`` best, one of the figure ``look`` if there is one."""
        return self.named(token(words)) or self._finder.best(words, look)


def home_folder() -> Path:
    """Where the packs of this KT are, each in a folder of its own."""
    return config_path() / "stickers"


_shelf = Shelf([])
_state: list[tuple[str, str, int]] | None = None


def shelf() -> Shelf:
    """The stickers there are; what was read stays until a pack changes (blocking)."""
    global _shelf, _state
    folders = _folders()
    state = [
        (name, str(folder), mtime)
        for name, folder in folders.items()
        if (mtime := _changed(folder / PACK_FILE))
    ]
    if state != _state:
        packs = [read_pack(Path(folder), name) for name, folder, _ in state]
        _shelf, _state = Shelf([pack for pack in packs if pack is not None]), state
    return _shelf


def _folders() -> dict[str, Path]:
    home = home_folder()
    found = {
        folder.name: folder
        for folder in (sorted(home.iterdir()) if home.is_dir() else [])
        if not folder.name.startswith(".")
    }
    return _of_packages(packages_fingerprint()) | found


@lru_cache(maxsize=1)
def _of_packages(_installed: tuple) -> dict[str, Path]:
    found = {}
    for package, entry in iter_package_sticker_entries():
        root, path = get_package_root(package), entry.get("path")
        if root is not None and isinstance(path, str):
            found[f"{package}.{entry['name']}"] = root / path
    return found


def _changed(file: Path) -> int:
    try:
        return file.stat().st_mtime_ns
    except OSError:
        return 0


__all__ = ["Shelf", "home_folder", "shelf"]
