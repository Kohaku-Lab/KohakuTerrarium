"""Which logins of the host a worker gets for the creatures it runs.

A login is first lent while the host has a request open that makes the worker build a
creature or change its model, and only a login that request uses. What a creature
needs is named by the request, or by a config that lies on the worker; the host
cannot read the latter, so such a request gives out few logins, whichever they are.

The models for compactions, for pictures and for the summaries of sessions serve every
creature and the default model each one that names none, so their logins go to each worker
the host has run something, also when the model is chosen later.
"""

from collections import OrderedDict
from collections.abc import Callable
from typing import Any, Protocol

from kohakuterrarium.laboratory._internal.app.rights import OpenRequest
from kohakuterrarium.llm.pictures.choice import get_picture_model, usual
from kohakuterrarium.llm.profiles.compaction.model import get_compact_model
from kohakuterrarium.llm.profiles.resolve import get_default_model
from kohakuterrarium.machines.profile_record import profile_record
from kohakuterrarium.session.readonly.models import config_models
from kohakuterrarium.studio.identity.session_summary import load_settings
from kohakuterrarium.terrarium.service.limited import unlimited_type
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

CODEX = "codex"

# How many logins one request with a config on the worker can give out: those of
# the creature and of its sub-agents.
MAX_UNNAMED_LOGINS = 8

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


def _picture_selectors(body: dict[str, Any]) -> list[str]:
    return [(body.get("args") or {}).get("model") or ""]


# Requests that make a worker build a model, and the selectors each names; None
# when only the worker can read them. A node operation goes by its own name.
LOGIN_REQUESTS: dict[tuple[str, str], Callable[[dict[str, Any]], list[str] | None]] = {
    ("terrarium.runtime", "add_creature"): _creature_selectors,
    ("terrarium.runtime", "spawn_creature"): lambda _body: None,
    ("terrarium.runtime", "apply_recipe"): _recipe_selectors,
    ("terrarium.runtime", "switch_model"): lambda body: [body.get("model") or ""],
    ("terrarium.session", "resume"): lambda body: list(body.get("models") or ()),
    ("terrarium.node", "pictures.choose_for_one"): _picture_selectors,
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

    def check(self, node_id: str, provider: str) -> None:
        """Raise unless ``node_id`` gets the login of ``provider`` now.

        One it has got before is given again at any time: the creature works on, and
        its sub-agents start with it later.
        """
        instance = self._host.client_instance(node_id)
        if instance is None:
            raise LoginNotLentError(f"{node_id!r} is not connected")
        if provider in self._lent.get(instance, ()):
            return
        shared = instance in self._lent and any(
            provider in (_logins_of(model) or ())
            for model in (
                get_compact_model(),
                get_default_model(),
                load_settings().model,
                get_picture_model() or usual(),
            )
        )
        if not shared and not self._used(node_id, provider):
            logger.warning("login not lent", node=node_id, provider=provider)
            raise LoginNotLentError(
                f"nothing this host has {node_id!r} run uses the login of {provider!r}"
            )
        logger.info("login lent", node=node_id, provider=provider)
        self._remember(instance).add(provider)

    def note_work(self, node_id: str) -> None:
        """Remember a worker that asks while the host has it run something."""
        instance = self._host.client_instance(node_id)
        requests = self._host.open_requests(node_id)
        if instance and any(_kind(request) in LOGIN_REQUESTS for request in requests):
            self._remember(instance)

    def _remember(self, instance: str) -> set[str]:
        """The logins lent to a worker process, which is known from now on."""
        lent = self._lent.setdefault(instance, set())
        self._lent.move_to_end(instance)
        while len(self._lent) > MAX_REMEMBERED_WORKERS:
            self._lent.popitem(last=False)
        return lent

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
