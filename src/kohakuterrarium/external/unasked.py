"""What a turn that a plugin stopped before it began was to say, kept in the session."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.external.types import ExternalInput
from kohakuterrarium.llm.message import ImagePart, normalize_content_parts

UNASKED_SUFFIX = "external_unasked"
_PLAIN = (str, int, float, bool)


@dataclass(frozen=True)
class Unasked:
    """One input that the harness was not given, with the turn and branch it is of."""

    item: ExternalInput
    turn_index: int
    branch_id: int

    def is_current(self, turn_index: int, branch_id: int) -> bool:
        """Whether it is neither of a later turn nor of another branch of this one."""
        if self.turn_index == turn_index:
            return self.branch_id == branch_id
        return self.turn_index < turn_index


def packed(waiting: Iterable[Unasked]) -> list[dict[str, Any]]:
    """``waiting`` as the session keeps it."""
    rows = []
    for one in waiting:
        item = one.item
        about = {k: v for k, v in item.metadata.items() if isinstance(v, _PLAIN)}
        rows.append(
            {
                "text": item.text,
                "kind": item.kind,
                "images": [image.to_dict() for image in item.images],
                "files": [file.to_dict() for file in item.files],
                "source": item.source,
                "channel": item.channel,
                "sender": item.sender,
                "metadata": about,
                "turn_index": one.turn_index,
                "branch_id": one.branch_id,
            }
        )
    return rows


def unpacked(rows: Any) -> list[Unasked]:
    """What :func:`packed` gave; empty for anything else."""
    waiting = []
    for row in rows if isinstance(rows, list) else ():
        given = dict(row)
        turn_index, branch_id = given.pop("turn_index"), given.pop("branch_id")
        parts = normalize_content_parts(given.pop("images"))
        images = tuple(p for p in parts or () if isinstance(p, ImagePart))
        files = tuple(normalize_content_parts(given.pop("files", [])) or ())
        item = ExternalInput(**given, images=images, files=files)
        waiting.append(Unasked(item, turn_index, branch_id))
    return waiting


__all__ = ["UNASKED_SUFFIX", "Unasked", "packed", "unpacked"]
