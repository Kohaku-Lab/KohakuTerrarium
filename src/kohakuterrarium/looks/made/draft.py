"""A look that is being made: its pictures come one by one or in a package.

All of it requires blocking. A draft is a folder of its own. The pictures lie in it as
small frames, never as the files that came in.
"""

import secrets
import shutil
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.looks.made.faults import LookFault
from kohakuterrarium.looks.made.limits import (
    ACT,
    ACTS,
    DRAFT,
    MOODS,
    NEEDED,
    PARTS,
    is_part,
    title_of,
)
from kohakuterrarium.looks.made.package import read_package
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.atomic import read_json, write_atomic, write_json

if TYPE_CHECKING:
    from kohakuterrarium.looks.made.clip import Clip

# They bring the picture library, which a server does not need to start.
build = deferred("kohakuterrarium.looks.made.build:build")
read_clip = deferred("kohakuterrarium.looks.made.clip:read_clip")
save_frames = deferred("kohakuterrarium.looks.made.clip:save_frames")
load_frames = deferred("kohakuterrarium.looks.made.clip:load_frames")

FACTS = "draft.json"
KEPT_S = 24 * 3600
NAME_SHOWN = 80
UNUSED_SHOWN = 8
# One change at a time: a large picture fills much memory for a moment.
_changing = threading.Lock()


class Drafts:
    """The drafts of one account, in ``folder``."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def begin(self, package: bytes | None = None) -> dict[str, Any]:
        """A new draft, with the pictures of a zip file when one is given."""
        files: dict[str, tuple[str, bytes | LookFault]] = {}
        unused: list[str] = []
        if package is not None:
            try:
                files, unused = read_package(package)
            except LookFault as fault:
                return {"id": "", "fault": fault.shown()}
        self._forget_old()
        draft = DRAFT + secrets.token_hex(8)
        (self._folder / draft).mkdir(parents=True)
        facts = {"parts": {}, "unused": [name[:NAME_SHOWN] for name in unused]}
        with _changing:
            return self._put(draft, facts, files)

    def put(self, draft: str, part: str, name: str, content: bytes) -> dict[str, Any]:
        """Take ``content`` as one picture of the draft, instead of what was there.

        ``part`` is "act" for another act; it is called as its file ``name``, and takes the
        place of one of that name.
        """
        if part != ACT and not is_part(part):
            raise InvalidRequestError(f"A look has {', '.join((*PARTS, ACT))}")
        with _changing:
            facts = self.facts(draft)
            if part == ACT:
                part = _act_for(title_of(name) or ACT, facts["parts"])
            return self._put(draft, facts, {part: (name, content)})

    def drop(self, draft: str, part: str) -> dict[str, Any]:
        """Take one picture out of the draft."""
        with _changing:
            facts = self.facts(draft)
            facts["parts"].pop(part, None)
            return self._put(draft, facts, {})

    def discard(self, draft: str) -> None:
        shutil.rmtree(self.path(draft), ignore_errors=True)

    def facts(self, draft: str) -> dict[str, Any]:
        facts = read_json(self.path(draft) / FACTS)
        if facts is None:
            raise NotFoundError(f"There is no draft {draft!r}")
        return facts

    def path(self, draft: str) -> Path:
        """The folder of a draft; the id is all a caller says of it."""
        if not (draft.startswith(DRAFT) and draft.removeprefix(DRAFT).isalnum()):
            raise NotFoundError(f"There is no draft {draft!r}")
        return self._folder / draft

    def _put(
        self,
        draft: str,
        facts: dict[str, Any],
        files: Mapping[str, tuple[str, bytes | LookFault]],
    ) -> dict[str, Any]:
        """Read ``files`` into the draft, build it again and say what it is now."""
        path = self.path(draft)
        for part, (name, content) in files.items():
            about: dict[str, Any] = {"file": name[:NAME_SHOWN]}
            if part not in PARTS:
                about["title"] = title_of(name) or ACT
            facts["parts"][part] = about
            try:
                if isinstance(content, LookFault):
                    raise content
                clip = read_clip(content, moves=part not in ("still", "face"))
            except LookFault as fault:
                about["fault"] = fault.shown()
                continue
            about["clip"] = save_frames(path / f"{part}.frames", clip)
            about["notes"] = _notes(part, clip)
        good = {part: one for part, one in facts["parts"].items() if "clip" in one}
        facts["look"] = None
        if "still" in good:
            clips = {
                part: load_frames(path / f"{part}.frames", one["clip"])
                for part, one in good.items()
            }
            pictures, look = build(clips)
            for name, content in pictures.items():
                write_atomic(path / f"{name}.webp", content)
            version = time.time_ns() // 1_000_000
            acts = {
                part: {
                    "title": one["title"],
                    "mood": MOODS.get(one["title"].lower(), "idle"),
                }
                for part, one in good.items()
                if part not in PARTS
            }
            facts["look"] = {
                **look,
                "acts": acts,
                "pictures": list(pictures),
                "version": version,
            }
        write_json(path / FACTS, facts)
        return shown(draft, facts)

    def _forget_old(self) -> None:
        """Remove drafts that nobody has gone on with for a day."""
        if not self._folder.is_dir():
            return
        for path in self._folder.glob(f"{DRAFT}*"):
            if path.stat().st_mtime < time.time() - KEPT_S:
                shutil.rmtree(path, ignore_errors=True)


def _act_for(title: str, parts: Mapping[str, Any]) -> str:
    """The id for an act of that title: that of the one it replaces, else a free one."""
    for part, one in parts.items():
        if one.get("title") == title:
            return part
    ids = (f"{ACT}-{number}" for number in range(1, ACTS + 1))
    free = next((one for one in ids if one not in parts), None)
    if free is None:
        raise InvalidRequestError(str(LookFault("acts")))
    return free


def shown(draft: str, facts: Mapping[str, Any]) -> dict[str, Any]:
    """What a client sees of a draft; ``missing`` has to come before it can be kept."""
    parts = {
        part: {
            key: one[key] for key in ("file", "title", "fault", "notes") if key in one
        }
        for part, one in facts["parts"].items()
    }
    missing = [part for part in NEEDED if "clip" not in facts["parts"].get(part, {})]
    look = facts.get("look")
    return {
        "id": draft,
        "fault": None,
        "parts": parts,
        "missing": missing,
        "unused": facts["unused"][:UNUSED_SHOWN],
        "look": look and {"id": draft, "name": "", **look},
    }


def _notes(part: str, clip: "Clip") -> list[str]:
    """What may surprise in a picture that is taken all the same."""
    loop = part in PARTS and part not in ("still", "face")
    stands_still = loop and len(clip.frames) == 1
    return ["opaque"] * clip.is_opaque + ["stands_still"] * stands_still


__all__ = ["Drafts"]
