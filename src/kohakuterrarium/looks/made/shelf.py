"""The looks an account has made, each in a folder of its own (requires blocking)."""

import re
import shutil
import time
import unicodedata
from collections.abc import Sequence
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.looks.made.limits import (
    DRAFT,
    NAME_CHARS,
    is_part,
    plain,
)
from kohakuterrarium.looks.own import MADE, MADE_ID, own_looks
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.looks.made.draft import Drafts

logger = get_logger(__name__)

# Only who makes a look needs it.
open_drafts = deferred("kohakuterrarium.looks.made.draft:Drafts")

LOOK = "look.json"
# A look made where Pillow has no WebP lies there as PNG.
_ENDINGS = (".webp", ".png")
SLEEP = "sleep"
# What the page needs to draw one.
_WHOLE = {"name", "color", "loops", "pictures", "version"}


def looks_folder(session_dir: Path) -> Path:
    """Where the looks of the account are whose sessions are in ``session_dir``."""
    return Path(session_dir).parent / "looks"


class MadeLooks:
    """The looks in ``folders``; a new one goes to the first of them."""

    def __init__(self, folders: Sequence[Path]) -> None:
        self._folders = list(folders)

    @cached_property
    def drafts(self) -> "Drafts":
        """The looks that are being made."""
        return open_drafts(self._folders[0] / "drafts")

    def all(self) -> list[dict[str, Any]]:
        """Every look as the page needs it, the oldest first."""
        found: dict[str, dict[str, Any]] = {}
        for folder in self._folders:
            for path in folder.glob(f"{MADE}*/{LOOK}"):
                name = path.parent.name
                if name in found or not MADE_ID.fullmatch(name):
                    continue
                look = read_json(path)
                if not isinstance(look, dict) or not _WHOLE <= look.keys():
                    logger.warning("A look cannot be read", path=str(path))
                else:
                    found[name] = {**look, "id": name}
        return sorted(found.values(), key=lambda look: look["version"])

    def has(self, look: str) -> bool:
        return self._find(look) is not None

    def acts(self, look: str) -> dict[str, str]:
        """What a Gems may have ``look`` do: the name it says, and the act it is.

        A name of KT's own set stands with its meaning, as ``name (meaning)``.
        """
        if own := own_looks().get(look):
            return {
                **{f"{act} ({means})": act for act, means in own.acts},
                SLEEP: SLEEP,
            }
        folder = self._find(look)
        said = (read_json(folder / LOOK) if folder else None) or {}
        found = {one["title"]: act for act, one in said.get("acts", {}).items()}
        return {**found, SLEEP: SLEEP} if SLEEP in said.get("loops", {}) else found

    def check(self, look: str) -> None:
        """Raise when neither KT nor the account has ``look``."""
        if look not in own_looks() and not self.has(look):
            made = [f"{one['id']} ({one['name']})" for one in self.all()]
            known = ", ".join([*own_looks(), *made])
            raise InvalidRequestError(f"There is no look {look!r}: {known}")

    def picture(self, look: str, name: str) -> Path:
        """The file of one picture of a look or of a draft."""
        if not is_part(name):
            raise NotFoundError(f"There is no picture {name!r}")
        if look.startswith(DRAFT):
            folder = self.drafts.path(look)
        else:
            folder = self._get(look)
        paths = (folder / f"{name}{ending}" for ending in _ENDINGS)
        path = next((path for path in paths if path.is_file()), None)
        if path is None:
            raise NotFoundError(f"{look} has no picture {name!r}")
        return path

    def keep(self, draft: str, name: str) -> dict[str, Any]:
        """Make a look of a draft that lacks nothing."""
        name = plain(name)
        if not name or len(name) > NAME_CHARS:
            raise InvalidRequestError(
                f"A look needs a name of at most {NAME_CHARS} characters"
            )
        facts = self.drafts.facts(draft)
        look = facts.get("look")
        if look is None:
            raise InvalidRequestError("A look needs its picture 'still'")
        made = self._free_id(name)
        folder = self._folders[0] / made
        folder.mkdir()
        for picture in look["pictures"]:
            source = self.picture(draft, picture)
            shutil.copyfile(source, folder / source.name)
        kept = {**look, "name": name, "version": time.time_ns() // 1_000_000}
        # A folder counts as a look from this file on.
        write_json(folder / LOOK, kept)
        self.drafts.discard(draft)
        return {**kept, "id": made}

    def remove(self, look: str) -> None:
        folder = self._get(look)
        (folder / LOOK).unlink()
        shutil.rmtree(folder, ignore_errors=True)

    def _get(self, look: str) -> Path:
        folder = self._find(look)
        if folder is None:
            raise NotFoundError(f"There is no look {look!r}")
        return folder

    def _find(self, look: str) -> Path | None:
        if not MADE_ID.fullmatch(look):
            return None
        places = (folder / look for folder in self._folders)
        return next((path for path in places if (path / LOOK).is_file()), None)

    def _free_id(self, name: str) -> str:
        """An id from the Latin letters of the name, else a number."""
        latin = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
        base = re.sub(r"[^a-z0-9]+", "-", latin.lower()).strip("-") or "look"
        number, made = 1, MADE + base
        while any((folder / made).exists() for folder in self._folders):
            number += 1
            made = f"{MADE}{base}-{number}"
        return made


__all__ = ["MADE", "MadeLooks", "looks_folder"]
