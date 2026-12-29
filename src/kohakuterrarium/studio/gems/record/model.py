"""One Gem: who it is, what it is for, and where its life stands."""

from dataclasses import asdict, dataclass, field, fields
from typing import Any

from kohakuterrarium.studio.gems.record.former import purpose_of
from kohakuterrarium.studio.gems.record.settings import GemSettings


@dataclass
class GemState:
    """What the next wake-up is computed from, and what a restart must know."""

    created: float = 0.0
    session_path: str = ""
    # Its creature in that session, which may have others in it.
    creature_id: str = ""
    # The name that the session and the creature got from it, and those it had before.
    called: str = ""
    former_names: list[str] = field(default_factory=list)
    # The state of the files of its creature that it was last made of, or last could not
    # be made of; and what was wrong with them.
    files_seen: str = ""
    files_fault: str = ""
    # Whether its session is yet to take ``Gem.model``, chosen when that could not be;
    # None in a file from before a choice reached the session.
    model_waits: bool | None = None
    # The ``FORM`` of the prompt its conversation goes on with.
    prompt_form: int = 1
    last_wake: float | None = None
    last_end: float | None = None
    # Times up to here belong to a wake that has happened.
    used_until: float = 0.0
    # When it woke for a missed time and took the first one of that day with it.
    early_at: float | None = None
    chosen_at: float | None = None
    chosen_for: str = ""
    rest_until: float | None = None
    # When a rest until the next morning began; None for another end.
    rest_from: float | None = None
    # Failed or cut wakes in a row, and what they were for.
    failures: int = 0
    unfinished: list[str] = field(default_factory=list)
    error: str = ""
    # Wakes that found its session lost since it was last loaded.
    lost: int = 0
    # The process it lives in, and whether its session is being loaded there.
    boot_id: str = ""
    loads: bool = False
    # The wake that is running: {"at", "reasons"}.
    open_wake: dict[str, Any] | None = None
    # The last news a finished wake has told it.
    news_seen: int = 0
    # News up to here has already woken it, also if that wake failed.
    news_tried: int = 0
    # Later news that went straight into a turn it was in.
    news_handed: list[int] = field(default_factory=list)
    # Letters from groups in which somebody spoke to it and has seen nothing of it since:
    # {"seq", "place", "asked_by", "asked"}.
    asked: list[dict[str, Any]] = field(default_factory=list)
    # In which rooms the user called it: :mod:`kohakuterrarium.studio.manage.record.calls`.
    called_into: list[dict[str, Any]] = field(default_factory=list)
    # When the last finished wake began that was told what changed in KT until then.
    looked_at: float | None = None
    # Up to when it was told what others wrote in the book about the user, and of which
    # days in it, as ``told.coming`` marks them.
    book_seen: float | None = None
    days_told: list[str] = field(default_factory=list)
    # Whether KT has switched on what it remembers of earlier things.
    remembers: bool = False
    # Machines that could not be asked then, and since when nothing is known of them.
    silent: dict[str, float] = field(default_factory=dict)
    # When, on the last day, another manager wrote to it, and when it wrote to that one.
    letters_from: dict[str, list[float]] = field(default_factory=dict)
    letters_to: dict[str, list[float]] = field(default_factory=dict)
    # What happened outside KT since its last wake and is to wake it, as
    # :class:`kohakuterrarium.utils.timing.happenings.Happening`.
    happened: list[dict[str, Any]] = field(default_factory=list)
    # Session files it hears from: "always", or "once" until the next end.
    follows: dict[str, str] = field(default_factory=dict)
    # What it was told of sessions on other machines; see ``ListenerState``.
    told_elsewhere: dict[str, dict[str, Any]] = field(default_factory=dict)
    # The act its figure shows until it wakes again, empty for what is usual.
    figure: str = ""


@dataclass
class Gem:
    """A creature with a purpose of its own in the whole KT."""

    id: str
    name: str
    creature: str = ""
    # What a new session starts with, "" for that of its creature or the default one.
    # A session that is loaded has its own: see ``host/choice.py``.
    model: str = ""
    # The id of its picture; see ``kohakuterrarium.looks``.
    look: str = ""
    purpose: str = ""
    looks_after: list[str] = field(default_factory=list)
    settings: GemSettings = field(default_factory=GemSettings)
    state: GemState = field(default_factory=GemState)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, saved: dict[str, Any]) -> "Gem":
        """A Gem from its file; fields this version does not know are left out."""
        state = saved.get("state") if isinstance(saved.get("state"), dict) else {}
        known = {f.name for f in fields(GemState)}
        return cls(
            id=str(saved["id"]),
            name=str(saved.get("name") or saved["id"]),
            creature=str(saved.get("creature") or ""),
            model=str(saved.get("model") or ""),
            look=str(saved.get("look") or ""),
            purpose=purpose_of(saved),
            looks_after=[str(place) for place in saved.get("looks_after") or []],
            settings=GemSettings.from_dict(saved.get("settings")),
            state=GemState(**{k: v for k, v in state.items() if k in known}),
        )


def keeper_of(gem: Gem) -> dict[str, str]:
    """A Gem as the one who keeps the file of its session."""
    return {"kind": "gem", "id": gem.id}


__all__ = ["Gem", "GemState", "keeper_of"]
