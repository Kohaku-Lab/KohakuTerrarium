"""Whether a child may work at the other computer that its config names."""

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.hypha.errors import PlaceTextError
from kohakuterrarium.hypha.place import SSH, Place
from kohakuterrarium.hypha.saved import SavedPlaces, not_open, open_to_accounts
from kohakuterrarium.terrarium.tools.context import GroupContext
from kohakuterrarium.utils.limits import limits_of


def place_refusal(gctx: GroupContext, config: AgentConfig) -> str:
    """Why the caller may not have a child that works where ``config`` says, or empty
    (blocking).

    For a caller that a sandbox holds, a computer it does not work at itself is one on
    the network.
    """
    if not config.works_at:
        return ""
    try:
        place = SavedPlaces().find(config.works_at)
    except PlaceTextError as error:
        return str(error)
    if limits_of(gctx.caller.agent) is not None and not open_to_accounts(place):
        return not_open(place)
    if gctx.network is None:
        return ""
    refused = gctx.network.check(*_address(place))
    return f"it would work at {place.label}. {refused}" if refused else ""


def _address(place: Place) -> tuple[str, int]:
    target, port = place.ssh_target() if place.kind == SSH else (place.target, "")
    return target.rpartition("@")[2], int(port or 22)


__all__ = ["place_refusal"]
