"""The :class:`Refusal` for an address that was not reached."""

from typing import Any

from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.launcher.outside.told import Way, why
from kohakuterrarium.utils.refusal import Refusal

known_proxy = deferred("kohakuterrarium.launcher.outside.proxies:known_proxy")


def refusal_by(way: Way, service: str = "", **names: Any) -> Refusal:
    """What ``way`` means for ``service``, which is the host where it has no name."""
    said = way.said
    if way.service != way.host:
        service = way.service
    elif not service:
        service = way.host
    elif way.host not in service:
        said = f"{way.host}: {said}"
    return Refusal(way.kind, service, **names, said=" ".join(said.split()))


def unreached(
    error: BaseException | str, url: str, service: str = "", **names: Any
) -> Refusal:
    """What the failed connection to ``url`` means; ``error`` may be a program's words."""
    return refusal_by(why(error, url, known_proxy(url) or ""), service, **names)


__all__ = ["refusal_by", "unreached"]
