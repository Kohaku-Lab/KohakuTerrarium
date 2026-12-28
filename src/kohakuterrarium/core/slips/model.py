"""One slip, and the session event it becomes once it is placed."""

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

SLIP_EVENT = "slip"

Pair = tuple[int, int]


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


@dataclass(frozen=True, slots=True)
class Slip:
    """Text the model reads beside a message, and the user does not.

    ``source`` and ``key`` name what it is about. ``in_summary`` says whether a
    compaction may use it. ``meta`` is kept with it and never shown to the model.
    ``pair`` is the turn and branch it was written for. ``back`` binds it to a
    message of the user, counted back from the newest one recorded before it.
    ``lasting`` says whether it still waits after the session was closed. ``made`` is
    when it was written, 0 when that is not known.
    """

    text: str
    source: str
    key: str | None = None
    in_summary: bool = False
    meta: dict[str, Any] = field(default_factory=dict)
    pair: Pair | None = None
    back: int | None = None
    lasting: bool = False
    id: str = field(default_factory=_new_id)
    made: float = field(default_factory=time.time, compare=False)

    def info(self) -> dict[str, Any]:
        """What a message keeps about the slip beside its text."""
        return {
            "id": self.id,
            "source": self.source,
            "key": self.key,
            "in_summary": self.in_summary,
            "meta": dict(self.meta),
            **({"back": self.back} if self.back is not None else {}),
        }

    def payload(self) -> dict[str, Any]:
        """The fields of the slip's session event."""
        info = self.info()
        return {"slip_id": info.pop("id"), "slip_text": self.text, **info}


def slip_from_info(text: str, info: dict[str, Any]) -> Slip:
    """The slip a message or an event describes."""
    meta, back = info.get("meta"), info.get("back")
    return Slip(
        text=text,
        source=str(info.get("source") or ""),
        key=info.get("key"),
        in_summary=bool(info.get("in_summary")),
        meta=dict(meta) if isinstance(meta, dict) else {},
        back=back if isinstance(back, int) else None,
        id=str(info.get("id") or info.get("slip_id") or _new_id()),
        made=float(info.get("made") or 0),
    )
