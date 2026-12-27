"""The service, the rights and the session folder of a request.

A server without accounts has one node for every request. With accounts each has its
own, from :class:`~kohakuterrarium.api.auth.nodes.scopes.Scopes`.
"""

import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import Depends
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.config import AuthConfig, load_auth_config
from kohakuterrarium.api.auth.dependencies import (
    get_auth_config,
    get_optional_user,
    login_required_error,
    refuse_anonymous,
)
from kohakuterrarium.api.auth.nodes.scopes import (
    AccountShutError,
    Scopes,
    _user_session_dir,
)
from kohakuterrarium.api.caller.work_folders import WorkFolders, get_work_folders
from kohakuterrarium.api.node import make_node
from kohakuterrarium.machines.node.host import HostNode
from kohakuterrarium.studio.identity.drive_settings import settings as drive_settings
from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.utils.config_dir import config_dir, saved_sessions_dirs
from kohakuterrarium.utils.file.path import env_fs_path_text

# The node of a server without accounts, and the service its requests get.
_node: HostNode | None = None
_service: Any = None
# Requests ask from several threads at once.
_making = threading.Lock()


def _session_dir() -> str:
    """Resolve the live session directory with ``KT_SESSION_DIR`` precedence.

    Resolving on each call also allows ``KT_CONFIG_DIR`` changes to affect the
    fallback path rather than freezing environment state at import time.
    """
    explicit = os.environ.get("KT_SESSION_DIR")
    if explicit:
        return env_fs_path_text(explicit)
    return str(config_dir() / "sessions")


def all_session_dirs() -> list[Path]:
    """The session folder of the server itself and that of every account."""
    return saved_sessions_dirs()


def shared_node() -> HostNode:
    """The node of a server without accounts, made at the first call (any thread)."""
    global _node, _service
    with _making:
        if _node is None:
            made = make_node(_session_dir(), **drive_settings.resolve_drive_kwargs())
            _node, _service = made, made.service
        return _node


def set_service(service: TerrariumService | None) -> None:
    """Have a server without accounts use ``service``, or make its own again."""
    global _node, _service
    with _making:
        _node, _service = None, service


async def stop_shared() -> None:
    """Stop what :func:`get_service_legacy` gives; the next call starts anew."""
    global _node, _service
    with _making:
        node, service = _node, _service
        _node = None
        if node is not None and service is node.service:
            _service = None
    if node is not None:
        await node.stop()
    elif service is not None:
        await service.engine.shutdown()


def _config_of(state: Any) -> AuthConfig:
    config = getattr(state, "auth_config", None)
    return config if isinstance(config, AuthConfig) else load_auth_config()


def has_accounts(state: Any) -> bool:
    """Whether every account of the app with this ``state`` has a node of its own."""
    return getattr(state, "scopes", None) is not None and (
        _config_of(state).multi_user_enabled
    )


def needs_login(state: Any) -> bool:
    """Whether nobody uses the app with this ``state`` without an account."""
    return has_accounts(state) and _config_of(state).multi_user == "required"


def node_of(state: Any, user: User | None) -> HostNode:
    """The node of an account of the app with this ``state``."""
    if not has_accounts(state):
        return shared_node()
    scopes: Scopes = state.scopes
    return scopes.get_or_create(
        user.id if user is not None else None,
        is_admin=user is not None and user.role == "admin",
        limited=user is not None and user.limited,
    )


def service_of(state: Any, user: User | None) -> TerrariumService:
    """The service of an account of the app with this ``state``."""
    if not has_accounts(state):
        return get_service_legacy()
    return node_of(state, user).service


def service_for_account(state: Any, user_id: int | None) -> TerrariumService:
    """The service of an account by its id, with the rights it has now, for work without a
    request. Raises :class:`AccountShutError` for one that is gone."""
    if not has_accounts(state):
        return get_service_legacy()
    return state.scopes.get_or_create(user_id).service


def live_services(state: Any) -> list[TerrariumService]:
    """The services that run now, without making one."""
    if has_accounts(state):
        return state.scopes.live_services()
    return [] if _service is None else [_service]


def live_nodes(state: Any) -> dict[int | None, HostNode]:
    """The nodes that run now, by account; None for a server without accounts."""
    if has_accounts(state):
        return state.scopes.live_nodes()
    return {} if _node is None else {None: _node}


def awake_services(state: Any) -> list[TerrariumService]:
    """Those of :func:`live_services` whose node is not asleep.

    What is only asked or told of a node that runs is not worth to wake one.
    """
    return [
        one
        for one in live_services(state)
        if (directory := directory_of(one)) is None or not directory.asleep
    ]


def get_service(
    conn_info: HTTPConnection,
    user: User | None = Depends(get_optional_user),
) -> TerrariumService:
    """The service of an HTTP or WebSocket connection: the one of its account.

    Required accounts reject anonymous access first.
    """
    refuse_anonymous(conn_info, user)
    state = conn_info.app.state
    if conn_info.scope["type"] == "websocket" and has_accounts(state):
        state.scopes.visited(user.id if user is not None else None, conn_info)
    try:
        return service_of(state, user)
    except AccountShutError:
        raise login_required_error() from None


def get_node(
    conn_info: HTTPConnection,
    user: User | None = Depends(get_optional_user),
) -> HostNode | None:
    """The node behind :func:`get_service`; None when only a service was given."""
    service = get_service(conn_info, user)
    if has_accounts(conn_info.app.state):
        return node_of(conn_info.app.state, user)
    return _node if _node is not None and _node.service is service else None


def get_command_authority(
    conn_info: HTTPConnection,
    user: User | None = Depends(get_optional_user),
    work: WorkFolders = Depends(get_work_folders),
) -> CommandAuthority:
    """Return the rights that user commands of a connection run with."""
    if not get_auth_config(conn_info).multi_user_enabled:
        return CommandAuthority("user:local", True)
    if user is None:
        return CommandAuthority("user:anonymous", False)
    return CommandAuthority(f"user:{user.id}", True, work.by_machine())


def get_present_service(
    conn_info: HTTPConnection,
    user: User | None = Depends(get_optional_user),
) -> TerrariumService | None:
    """The service of a connection when it was made already."""
    refuse_anonymous(conn_info, user)
    if not has_accounts(conn_info.app.state):
        return _service
    node = present_node(conn_info.app.state, user)
    return None if node is None else node.service


def present_node(state: Any, user: User | None) -> HostNode | None:
    """The node of an account when it was made already, without waking it."""
    if not has_accounts(state):
        return _node
    return state.scopes.peek(user.id if user is not None else None)


def get_service_factory(
    conn_info: HTTPConnection,
    user: User | None = Depends(get_optional_user),
) -> Callable[[], TerrariumService]:
    """Return a request-scoped lazy service resolver."""
    resolved: TerrariumService | None = None

    def resolve() -> TerrariumService:
        nonlocal resolved
        if resolved is None:
            resolved = get_service(conn_info, user)
        return resolved

    return resolve


def resolve_request_session_dir(
    conn_info: HTTPConnection,
    user: User | None = Depends(get_optional_user),
) -> Path:
    """The folder of the caller's saved sessions; required accounts need a login."""
    refuse_anonymous(conn_info, user)
    if has_accounts(conn_info.app.state):
        return _user_session_dir(user.id if user is not None else None)
    return Path(_session_dir())


def get_service_legacy() -> TerrariumService:
    """The service of a server without accounts, for code without a request."""
    return _service if _service is not None else shared_node().service


async def open_shared() -> None:
    """Have the creatures of a server without accounts run from now on."""
    service = get_service_legacy()
    if _node is not None and _node.service is service:
        await _node.begin()
    else:
        service.engine._runtime_prompt.attach()
