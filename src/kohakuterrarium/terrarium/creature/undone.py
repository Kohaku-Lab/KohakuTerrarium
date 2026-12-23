"""Which changes of a creature the user took back: kept in its session, told to it."""

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any

from kohakuterrarium.terrarium.creature.naming import record_key

SOURCE = "undo"
_KEY = "changes"
# Of a longer change only the first lines are told; the creature can read the file.
_MAX_LINES = 12
_MAX_LINE = 200
_MAX_TOLD = 20


@dataclass(frozen=True)
class Undone:
    """One place of a change: ``key`` is ``<change id>:<number>``."""

    key: str
    path: str
    said: str


def describe(
    key: str, path: str, hunk: dict[str, Any] | None, by: str, *, again: bool
) -> Undone:
    """What the creature reads about one place that was taken back or made ``again``."""
    said = f"{path}" + (f", line {hunk['at']}" if hunk else "")
    said += f" (changed by your sub-agent {by})" if by else ""
    if hunk is None:
        said += ": the file is there again" if again else ": the new file is deleted"
        return Undone(key, path, said)
    gone, back = (hunk["old"], hunk["new"]) if again else (hunk["new"], hunk["old"])
    rows = [f"-{line}" for line in gone.splitlines()]
    rows += [f"+{line}" for line in back.splitlines()]
    shown = [row[:_MAX_LINE] for row in rows[:_MAX_LINES]]
    if len(rows) > len(shown):
        shown.append(f"[{len(rows) - len(shown)} more lines]")
    return Undone(key, path, "\n".join([said, *shown]))


def undone_keys(creature: Any) -> list[str]:
    """The places of the creature's changes that are taken back now."""
    store = getattr(creature.agent, "session_store", None)
    if store is None:
        return []
    try:
        kept = store.state.get(_state_key(creature)) or []
    except KeyError:
        return []
    return [key for key in kept if isinstance(key, str)]


def note_undone(creature: Any, places: Iterable[Undone], *, again: bool) -> None:
    """Keep that ``places`` were taken back or made ``again``, and tell the creature.

    It reads of it with its next message; nobody is woken.
    """
    places = list(places)
    if not places:
        return
    keys = [place.key for place in places]
    kept = [key for key in undone_keys(creature) if key not in keys]
    store = getattr(creature.agent, "session_store", None)
    if store is not None:
        store.state[_state_key(creature)] = kept if again else [*kept, *keys]
    _tell(creature.agent, places, again)


def _state_key(creature: Any) -> str:
    return f"{record_key(creature)}:undone"


def _tell(agent: Any, places: list[Undone], again: bool) -> None:
    waiting = agent.waiting_slip(SOURCE, _KEY)
    told = {"undone": [], "again": [], **(waiting.meta if waiting else {})}
    here, other = ("again", "undone") if again else ("undone", "again")
    # What is not told yet and turned round again is no news.
    unsaid = {one["key"] for one in told[other]}
    told[other] = [
        one for one in told[other] if one["key"] not in {p.key for p in places}
    ]
    told[here] = [
        *told[here],
        *(asdict(place) for place in places if place.key not in unsaid),
    ]
    if not told["undone"] and not told["again"]:
        if waiting is not None:
            agent.withdraw_slip(waiting.id)
        return
    agent.add_slip(
        "\n".join(
            [
                *_part("The user undid these changes of yours", told["undone"]),
                *_part("The user made these changes of yours again", told["again"]),
            ]
        ),
        source=SOURCE,
        key=_KEY,
        in_summary=True,
        meta=told,
        lasting=True,
    )


def _part(head: str, places: list[dict[str, str]]) -> list[str]:
    if not places:
        return []
    lines = [f"[undo] {head}; the files on disk are changed already:"]
    lines += [place["said"] for place in places[:_MAX_TOLD]]
    if len(places) > _MAX_TOLD:
        paths = dict.fromkeys(place["path"] for place in places[_MAX_TOLD:])
        lines.append(f"and {len(places) - _MAX_TOLD} more in {', '.join(paths)}")
    return lines


__all__ = ["SOURCE", "Undone", "describe", "note_undone", "undone_keys"]
