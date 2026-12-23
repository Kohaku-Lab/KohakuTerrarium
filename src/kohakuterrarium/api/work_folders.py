"""Where one caller may work: the folders of this server and of connected machines.

A path is judged on the machine that holds it, because only that machine can follow
its links. Only limited accounts are held to their folders.
"""

import asyncio
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException

from kohakuterrarium.api.account_folder import get_account_folder, start_folder
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.dependencies import get_optional_user
from kohakuterrarium.api.auth.host_paths import (
    HostPaths,
    get_host_paths,
    refusal_detail,
    user_paths,
)
from kohakuterrarium.api.auth.kinds import folders_on, machines
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.auth.users import get_user_by_id
from kohakuterrarium.packages.resolve import is_package_ref
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.terrarium.service.open_folders import Judged, OpenFolders
from kohakuterrarium.utils.file.scope import Access

_ASK_SECONDS = 15.0


class WorkFolders:
    """The folders one caller may start, resume and move sessions in.

    ``own`` is the folder new sessions of an account start in on this server.
    """

    def __init__(
        self, paths: HostPaths, user: User | None = None, own: Path | None = None
    ) -> None:
        self._paths = paths
        self._named = user.folders if user is not None else ()
        self._own = own

    @property
    def paths(self) -> HostPaths:
        """What the caller may name on this server."""
        return self._paths

    @property
    def limited(self) -> bool:
        return self._paths.limited

    async def judge(
        self,
        values: Sequence[str],
        *,
        service: Any = None,
        node: str = HOST_NODE,
        base: str | None = None,
        access: Access = "write",
    ) -> Judged:
        """Judge ``values`` on ``node``; relative ones start at ``base``."""
        if node == HOST_NODE:
            return await asyncio.to_thread(self._paths.judge, values, access, base)
        folders = folders_on(self._named, node)
        if not folders:
            raise HTTPException(403, refusal_detail("outside", [], node))
        host = getattr(service, "host", None)
        if host is None:
            raise HTTPException(503, "Lab host not configured")
        try:
            answer = await host.request(
                to_node=node,
                namespace="terrarium.files",
                type="judge",
                body={
                    "folders": {"named": folders},
                    "paths": list(values),
                    "base": base,
                    "access": access,
                },
                timeout=_ASK_SECONDS,
            )
        except KeyError as exc:
            raise HTTPException(404, f"machine {node!r} is not connected") from exc
        error = (answer or {}).get("error")
        if error:
            outdated = error.get("kind") == "unknown_type"
            raise HTTPException(
                409,
                (
                    f"Update KohakuTerrarium on {node}: this version cannot limit folders"
                    if outdated
                    else f"{node} could not check the folder: {error.get('message')}"
                ),
            )
        return Judged(answer["refusals"], answer["paths"], answer["folders"])

    async def check(
        self,
        path: str,
        *,
        service: Any = None,
        node: str = HOST_NODE,
        base: str | None = None,
        access: Access = "write",
    ) -> str:
        """``path`` to use on ``node``, links followed; 403 when it is not open."""
        if not self.limited:
            return path
        judged = await self.judge(
            [path], service=service, node=node, base=base, access=access
        )
        if judged.refusals[0]:
            raise HTTPException(
                403, refusal_detail(judged.refusals[0], judged.folders, node)
            )
        return judged.paths[0]

    async def start_in(
        self, path: str | None, *, service: Any = None, node: str = HOST_NODE
    ) -> str | None:
        """The folder a new session works in; without a choice the account's own."""
        if not self.limited:
            return start_folder(path, node, self._own)
        if path:
            return await self.check(path, service=service, node=node)
        if node == HOST_NODE:
            return str(await asyncio.to_thread(self._paths.own_work_folder))
        judged = await self.judge([], service=service, node=node)
        if not judged.folders:
            raise HTTPException(403, refusal_detail("outside", [], node))
        return judged.folders[0]

    def by_machine(self) -> dict[str, OpenFolders] | None:
        """Where the caller may work on every machine; ``None`` without a limit."""
        if not self.limited:
            return None
        elsewhere = {
            node: OpenFolders(tuple(folders_on(self._named, node)))
            for node in machines(self._named)
        }
        return elsewhere | {HOST_NODE: self._paths.open_folders()}

    async def check_config(
        self,
        path: str,
        *,
        service: Any = None,
        node: str = HOST_NODE,
        base: str | None = None,
    ) -> None:
        """Raise a 403 unless a creature or team may be read from ``path``."""
        parts = path.replace("\\", "/").split("/")
        if not is_package_ref(path) or ".." in parts:
            await self.check(path, service=service, node=node, base=base, access="read")


def every_folder() -> WorkFolders:
    """Those of a server without accounts."""
    return WorkFolders(HostPaths(everything=True))


def account_folders(app: Any, user_id: int | None) -> WorkFolders:
    """Those of an account of ``app`` outside of a request (requires blocking)."""
    user = None
    if user_id is not None:
        with connection() as conn:
            user = get_user_by_id(conn, user_id)
    if user is not None and user.role == "admin":
        return WorkFolders(HostPaths(everything=True), user)
    return WorkFolders(user_paths(app, user), user)


def get_work_folders(
    paths: HostPaths = Depends(get_host_paths),
    user: User | None = Depends(get_optional_user),
    own: Path | None = Depends(get_account_folder),
) -> WorkFolders:
    """Dependency: the :class:`WorkFolders` of the request's caller."""
    return WorkFolders(paths, user, own)


__all__ = ["WorkFolders", "get_work_folders"]
