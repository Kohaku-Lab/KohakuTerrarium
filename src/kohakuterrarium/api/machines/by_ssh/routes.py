"""``/api/lab/ssh``: the servers that are machines by the user's SSH alone.

They are reached with the keys of whoever runs KT, so only administrators change them.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.dependencies import get_optional_user, verify_admin_token
from kohakuterrarium.api.routing import Router
from kohakuterrarium.hypha.errors import LineError, PlaceTextError
from kohakuterrarium.machines.by_ssh.errors import ServerError, UnknownServerError
from kohakuterrarium.machines.by_ssh.servers import SshServers
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile

router = Router(dependencies=[Depends(verify_admin_token)])


def the_servers(request: Request) -> SshServers:
    """Dependency: the servers of this KT; 404 in the app of a phone, which has no ssh."""
    if is_mobile_profile():
        raise HTTPException(404, "there is no ssh on a phone")
    return request.app.state.ssh_servers


@contextmanager
def _telling() -> Iterator[None]:
    try:
        yield
    except UnknownServerError as exc:
        raise HTTPException(404, f"no such server: {exc}") from exc
    except PlaceTextError as exc:
        raise HTTPException(
            422,
            {"of": "machine", "code": "no_login", "message": str(exc), "do": ""},
        ) from exc
    except (ServerError, LineError) as exc:
        raise HTTPException(409, exc.payload()) from exc


class AddRequest(BaseModel):
    """``text`` is a login or a name of the SSH config, ``folder`` another place there
    than the usual one, ``account`` whose machine it will be."""

    text: str = Field(max_length=300)
    folder: str = Field(default="", max_length=1000)
    account: int | None = None


class KeyRequest(BaseModel):
    key: str = Field(max_length=300)


class RemoveRequest(BaseModel):
    """``there``: also delete what KT put at the server, and ``anyway``: also when what its
    creatures wrote last did not come over here."""

    there: bool = False
    anyway: bool = False


@router.get("")
async def read_servers(servers: SshServers = Depends(the_servers)) -> dict[str, Any]:
    """Each server and how it stands."""
    return {"servers": servers.overview()}


@router.post("")
async def add_server(
    body: AddRequest,
    servers: SshServers = Depends(the_servers),
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """Make a server a machine: KT logs in, installs itself if it has to and connects.

    Answers at once with its ``id``; the list tells how it goes.
    """
    account = body.account if body.account is not None else getattr(user, "id", None)
    with _telling():
        added = await servers.add(body.text, folder=body.folder, account=account)
    return {"id": added, "servers": servers.overview()}


@router.post("/{server_id}/again")
async def try_again(
    server_id: str, servers: SshServers = Depends(the_servers)
) -> dict[str, Any]:
    """Do not wait for the next try."""
    with _telling():
        servers.again(server_id)
    return {"servers": servers.overview()}


@router.post("/{server_id}/key")
async def know_host(
    server_id: str, body: KeyRequest, servers: SshServers = Depends(the_servers)
) -> dict[str, Any]:
    """Accept the key of the server that the user has seen."""
    with _telling():
        await servers.know_host(server_id, body.key)
    return {"servers": servers.overview()}


@router.post("/{server_id}/remove")
async def remove_server(
    server_id: str,
    body: RemoveRequest,
    request: Request,
    servers: SshServers = Depends(the_servers),
) -> dict[str, Any]:
    """Have a server be no machine any more, and with ``there`` delete KT at it.

    ``reached`` is False when it did not answer; ``left`` is KT's folder when that is
    still there, and ``do`` the command that deletes it. What the machine did stays in the
    conversations here: before KT there is deleted it sends what is missing, and when that
    does not work the answer is 409 ``not_brought`` and nothing was deleted.
    """
    with _telling():
        done = await servers.remove(server_id, there=body.there, anyway=body.anyway)
    knows = None
    if pairing := done.pop("pairing"):
        removed = await request.app.state.remote_access.machines.remove(pairing)
        knows = (removed or {}).get("knows_code")
    return {**done, "knows_code": knows, "servers": servers.overview()}


__all__ = ["router"]
