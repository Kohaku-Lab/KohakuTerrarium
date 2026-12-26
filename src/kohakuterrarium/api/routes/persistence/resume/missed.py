"""Which sessions of a team did not come back by themselves, and why."""

from collections.abc import Collection, Iterator, Mapping
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import EndedMeanwhileError
from kohakuterrarium.studio.persistence.resume.one_at_a_time import GaveWayError
from kohakuterrarium.terrarium.multi_node.away.returns import Place
from kohakuterrarium.terrarium.multi_node.record import (
    HOST_NODE,
    record_of,
    teams_changed,
)

if TYPE_CHECKING:
    from kohakuterrarium.api.routes.persistence.resume.cluster import ClusterMember

# The attribute of an error that names the member whose resume it ended.
_MEMBER = "_kt_resume_member"


@contextmanager
def resuming(member: "ClusterMember") -> Iterator[None]:
    """Have an error tell that it is about ``member``, see :func:`failed_member`."""
    try:
        yield
    except Exception as exc:
        setattr(exc, _MEMBER, member)
        raise


def failed_member(error: BaseException) -> "ClusterMember | None":
    """The member whose resume failed, None when the error is about the whole team."""
    seen: BaseException | None = error
    while seen is not None:
        if (member := getattr(seen, _MEMBER, None)) is not None:
            return member
        seen = seen.__cause__
    return None


def unwanted_keys(error: BaseException) -> frozenset[str]:
    """The session files that a resume gave way for, none for another error."""
    cause = error.__cause__
    return cause.keys if isinstance(cause, GaveWayError) else frozenset()


def gave_way(error: BaseException) -> bool:
    """Whether a resume ended because the user stopped or ended a session of it.

    One that is being deleted may stay, for the deletion can fail.
    """
    seen: BaseException | None = error
    while seen is not None and not isinstance(
        seen, (GaveWayError, EndedMeanwhileError)
    ):
        seen = seen.__cause__
    return seen is not None and seen.how != "deleted"


def still_saved(
    service: Any, missed: Mapping[Place, Exception]
) -> dict[Place, Exception]:
    """``missed`` without the sessions of workers that were deleted meanwhile."""
    path_of = service.mirror.path_of
    return {
        place: why
        for place, why in missed.items()
        if place[0] == HOST_NODE or path_of(place[1]).exists()
    }


def keep_in_team(
    service: Any,
    missed: Collection[Place],
    running: Collection[Place],
    *,
    here_too: bool = False,
) -> None:
    """Have sessions of workers, and with ``here_too`` those of this computer, that did
    not come back stay in the team of those that run."""
    record = record_of(service)
    others = [place for place in missed if here_too or place[0] != HOST_NODE]
    if not running or not others:
        return
    beside = sorted(running)[0]
    team = record.team_of(service, beside[1])
    for place in others:
        record.awaited.add(place)
        if place[1] not in team:
            record.links[frozenset({place, beside})] = 1
    teams_changed(service)


__all__ = [
    "gave_way",
    "unwanted_keys",
    "failed_member",
    "keep_in_team",
    "resuming",
    "still_saved",
]
