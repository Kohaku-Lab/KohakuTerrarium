"""Which logins of the host a worker gets for the creatures it runs.

A login is lent while the host has a request open that makes the worker build a
creature or change its model, and only a login that request uses. What a creature
needs is named by the request, or by a config that lies on the worker; the host
cannot read the latter, so such a request gives out few logins, whichever they are.
"""

from collections import OrderedDict
from collections.abc import Callable
from typing import Any, Protocol

from kohakuterrarium.laboratory._internal.app.rights import OpenRequest
from kohakuterrarium.laboratory.profile_record import profile_record
from kohakuterrarium.session.readonly.models import config_models
from kohakuterrarium.terrarium.service.limited import unlimited_type
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

CODEX = "codex"

# How many logins one request with a config on the worker can give out: that of
# the config's profile and that of its provider.
MAX_UNNAMED_LOGINS = 2

# How many worker processes are remembered with the logins lent to them.
MAX_REMEMBERED_WORKERS = 256


class LoginNotLentError(PermissionError):
    """The worker runs nothing that uses the login it asks for."""


class LendingHost(Protocol):
    """What lending needs to know of the host."""

    def open_requests(self, node_id: str) -> list[OpenRequest]: ...

    def is_open(self, request_id: str) -> bool: ...

    def client_instance(self, node_id: str) -> str | None: ...


def _creature_selectors(body: dict[str, Any]) -> list[str] | None:
    config = body.get("config") or {}
    if config.get("kind") != "agent_config":
        return None
    return [*config_models(config.get("value") or {}), body.get("llm") or ""]


def _recipe_selectors(body: dict[str, Any]) -> list[str] | None:
    models = body.get("models")
    return None if models is None else [*models, body.get("llm") or ""]


# Requests that make a worker build a model, and the selectors each names; None
# when only the worker can read them. A node operation goes by its own name.
LOGIN_REQUESTS: dict[tuple[str, str], Callable[[dict[str, Any]], list[str] | None]] = {
    ("terrarium.runtime", "add_creature"): _creature_selectors,
    ("terrarium.runtime", "apply_recipe"): _recipe_selectors,
    ("terrarium.runtime", "switch_model"): lambda body: [body.get("model") or ""],
    ("terrarium.session", "resume"): lambda body: list(body.get("models") or ()),
}


def _kind(request: OpenRequest) -> tuple[str, str]:
    """What a request asks for, as :data:`LOGIN_REQUESTS` names it."""
    if request.namespace == "terrarium.node" and isinstance(request.body, dict):
        return request.namespace, str(request.body.get("name") or "")
    return request.namespace, unlimited_type(request.type)


def _logins_of(selector: str) -> set[str] | None:
    """The providers whose login a model selector uses; None when unknown here."""
    base = selector.partition("@")[0]
    provider, sep, _name = base.partition("/")
    try:
        profile = profile_record(base)
    except ValueError:
        profile = None
    if profile is None:
        return {provider} if sep else None
    logins = {profile["provider"]}
    if profile["backend_type"] == CODEX:
        logins.add(CODEX)
    return logins


class LoginLending:
    """Decide for one host whether a worker gets a login, and remember which it got."""

    def __init__(self, host: LendingHost) -> None:
        self._host = host
        # Per open request with a config on the worker, the logins given for it.
        self._unnamed: dict[str, set[str]] = {}
        self._lent: OrderedDict[str, set[str]] = OrderedDict()

    def check(self, node_id: str, provider: str, *, renewable: bool = False) -> None:
        """Raise unless ``node_id`` gets the login of ``provider`` now.

        A ``renewable`` login it has got before is given again at any time, as it
        runs out while the creature works.
        """
        instance = self._host.client_instance(node_id)
        if instance is None:
            raise LoginNotLentError(f"{node_id!r} is not connected")
        if renewable and provider in self._lent.get(instance, ()):
            return
        if not self._used(node_id, provider):
            logger.warning("login not lent", node=node_id, provider=provider)
            raise LoginNotLentError(
                f"nothing this host has {node_id!r} run uses the login of {provider!r}"
            )
        logger.info("login lent", node=node_id, provider=provider)
        self._lent.setdefault(instance, set()).add(provider)
        self._lent.move_to_end(instance)
        while len(self._lent) > MAX_REMEMBERED_WORKERS:
            self._lent.popitem(last=False)

    def _used(self, node_id: str, provider: str) -> bool:
        """Whether an open request of the host to ``node_id`` uses the login."""
        unnamed: list[str] = []
        for request in self._host.open_requests(node_id):
            selectors_of = LOGIN_REQUESTS.get(_kind(request))
            if selectors_of is None:
                continue
            selectors = selectors_of(request.body or {})
            logins = [_logins_of(one) for one in selectors or () if one]
            if any(provider in known for known in logins if known):
                return True
            if selectors is None or None in logins:
                unnamed.append(request.request_id)
        self._unnamed = {
            request_id: given
            for request_id, given in self._unnamed.items()
            if self._host.is_open(request_id)
        }
        for request_id in unnamed:
            given = self._unnamed.setdefault(request_id, set())
            if provider in given or len(given) < MAX_UNNAMED_LOGINS:
                given.add(provider)
                return True
        return False


__all__ = [
    "LOGIN_REQUESTS",
    "MAX_UNNAMED_LOGINS",
    "LendingHost",
    "LoginLending",
    "LoginNotLentError",
]
