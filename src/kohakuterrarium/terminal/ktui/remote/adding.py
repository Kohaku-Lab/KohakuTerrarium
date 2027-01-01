"""Adding a creature to a session in a server: what the machines of the server offer, and
starting it on one of them."""

from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.network.address import named

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.remote.session import RemoteSession


class RemoteAdding:
    def __init__(self, session: "RemoteSession") -> None:
        self._session = session

    async def machines(self) -> tuple[str, list[str]]:
        """The machine of the session, and every other one that is there."""
        session = self._session
        about = (
            await session.get(f"/api/sessions/active/{named(session.session_id)}") or {}
        )
        home = str(about.get("home_node") or HOST_NODE)
        try:
            status = await session.get("/api/lab/status") or {}
        except RemoteError:
            # a server from before it had any
            return home, []
        there = [HOST_NODE, *(str(c["node_id"]) for c in status.get("clients") or ())]
        return home, [one for one in there if one != home]

    async def offered(self, machine: str) -> list[dict[str, Any]]:
        """The creatures of ``machine``: ``name``, ``path`` and ``description``, with
        ``from_here`` for one that the server brings there."""
        return await self._session.get("/api/configs/creatures", on_node=machine) or []

    async def folder(self, machine: str) -> str:
        """Where creatures of ``machine`` work when nothing else is said."""
        about = await self._session.get("/api/configs/server-info", on_node=machine)
        return str((about or {}).get("workdir") or (about or {}).get("cwd") or "")

    async def has_folder(self, machine: str, folder: str) -> bool:
        """Whether there is such a folder on ``machine``; True when that cannot be told."""
        try:
            where = urlencode({"path": folder, "node": machine})
            await self._session.get(f"/api/files/browse?{where}")
        except RemoteError as exc:
            return exc.status not in (400, 404)
        return True

    @property
    def server(self) -> str:
        """The address of the server."""
        return self._session.base_url

    async def programs(self, machine: str, lang: str) -> list[dict[str, Any]]:
        """Claude Code, Codex and Antigravity as creatures: their state on ``machine``."""
        return await self._session.get("/api/programs", lang=lang, node=machine) or []

    async def prepare(self, program: str, machine: str, lang: str) -> dict[str, Any]:
        """What a creature of ``program`` is started with on ``machine``, or a ``problem``."""
        return await self._session.post(
            f"/api/programs/{named(program)}/prepare",
            timeout=None,
            params={"lang": lang, "node": machine},
        )

    async def add(self, config: str, name: str | None, llm: str = "") -> str:
        """Starts a creature on the machine of the session; its name."""
        label = name or named_by(config)
        model = {"llm": llm} if llm else {}
        await self._session.post(
            f"/api/sessions/active/{named(self._session.session_id)}/creatures",
            {"name": label, "config_path": config, "watched": True, **model},
            timeout=None,
        )
        await self._session.refresh_creatures()
        return label

    async def add_there(
        self,
        config: str,
        name: str | None,
        machine: str,
        folder: str,
        channel: str,
        llm: str = "",
    ) -> str:
        """Starts a creature on another machine and lets it into the session, where it
        listens and sends on ``channel``; its name."""
        session, label = self._session, name or named_by(config)
        begun = await session.post(
            "/api/sessions/active/creature",
            {
                "name": label,
                # it names the creature, not the session it joins
                "name_suggested": True,
                "config_path": config,
                "pwd": folder,
                "on_node": machine,
                "watched": True,
                **({"llm": llm} if llm else {}),
            },
            timeout=None,
        )
        cid = str(begun["creatures"][0]["creature_id"])
        team = f"/api/sessions/topology/{named(session.session_id)}"
        try:
            await session.post(
                f"{team}/merge/{named(begun['session_id'])}",
                params={"creature": cid, "channel": channel, "direction": "listen"},
            )
        except RemoteError as exc:
            raise RemoteError(
                say(
                    "{name} runs on {machine} in a session of its own: {why}",
                    name=label,
                    machine=machine,
                    why=exc.detail,
                )
            ) from exc
        await session.post(
            f"{team}/creatures/{named(cid)}/wire",
            {"channel": channel, "direction": "send"},
        )
        await session.refresh_creatures()
        return label


def named_by(config: str) -> str:
    """What a creature is called when nothing else is said: like its config."""
    return PurePosixPath(config.replace("\\", "/")).stem


__all__ = ["RemoteAdding", "named_by"]
