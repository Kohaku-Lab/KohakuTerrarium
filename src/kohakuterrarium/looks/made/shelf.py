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
from kohakuterrarium.looks.made.limits import DRAFT, NAME_CHARS, PARTS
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

    def check(self, look: str) -> None:
        """Raise when neither KT nor the account has ``look``."""
        if look not in own_looks() and not self.has(look):
            made = [f"{one['id']} ({one['name']})" for one in self.all()]
            known = ", ".join([*own_looks(), *made])
            raise InvalidRequestError(f"There is no look {look!r}: {known}")

    def picture(self, look: str, name: str) -> Path:
        """The file of one picture of a look or of a draft."""
        if name not in PARTS:
            raise NotFoundError(f"There is no picture {name!r}")
        if look.startswith(DRAFT):
            folder = self.drafts.path(look)
        else:
            folder = self._get(look)
        path = folder / f"{name}.webp"
        if not path.is_file():
            raise NotFoundError(f"{look} has no picture {name!r}")
        return path

    def keep(self, draft: str, name: str) -> dict[str, Any]:
        """Make a look of a draft that lacks nothing."""
        name = _plain(name)
        if not name or len(name) > NAME_CHARS:
            raise InvalidRequestError(
                f"A look needs a name of at most {NAME_CHARS} characters"
            )
        facts = self.drafts.facts(draft)
        look = facts.get("look")
        if look is None or "work" not in look["loops"]:
            raise InvalidRequestError("A look needs its pictures 'still' and 'working'")
        made = self._free_id(name)
        folder = self._folders[0] / made
        folder.mkdir()
        for picture in look["pictures"]:
            source = self.drafts.path(draft) / f"{picture}.webp"
            shutil.copyfile(source, folder / f"{picture}.webp")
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


def _plain(name: str) -> str:
    """The name on one line, without signs that nobody sees."""
    seen = (sign for sign in name if unicodedata.category(sign)[0] != "C")
    return " ".join("".join(seen).split())


__all__ = ["MADE", "MadeLooks", "looks_folder"]
