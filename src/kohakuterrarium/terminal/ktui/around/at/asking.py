"""What ``/at`` asks of the KT that has the creature: a server, or this program itself."""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.place import CALLED
from kohakuterrarium.hypha.saved import SavedPlaces
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.terrarium.service.node.calls import finish_job
from kohakuterrarium.utils.network.address import named

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

# A place that must be reached first, and an image that must be loaded.
REACH_S, MAKE_S = 90.0, 1800.0


class AskPlaces:
    def __init__(self, shell: "KtuiShell", entry: "Entry") -> None:
        self._kt = shell.kt
        self._entry = entry

    @property
    def _node(self) -> str:
        return getattr(self._entry.creature, "home", HOST_NODE)

    @property
    def home(self) -> str:
        """The machine it lives on, when that is another one than its session's."""
        return "" if self._node == HOST_NODE else self._node

    async def _here(self, do: str, **given: Any) -> Any:
        return await self._kt.engine().node_call(f"places.{do}", given)

    async def _of_creature(self, tail: str = "", body: Any = None) -> Any:
        session = self._kt.session
        creature = self._entry.creature.creature_id
        path = f"/api/sessions/{named(session.session_id)}/creatures/{named(creature)}/place"
        method = "POST" if tail else "PUT"
        answer = await session.request(method, path + tail, body, REACH_S)
        return answer.json()["works_at"]

    async def listed(self) -> list[dict[str, Any]]:
        """The saved places and the machines that call, ``name``, ``text`` and ``base``."""
        if self._kt.session is None:
            saved = await asyncio.to_thread(SavedPlaces().all)
            return [one.to_dict() for one in saved]
        told = await self._kt.get("/api/places")
        known = {one["base"] for one in told["places"]}
        calling = [
            {"name": name, "text": base, "base": base, "folder": "", "kind": CALLED}
            for name in told["callers"]
            if (base := f"{CALLED}:{name}") not in known
        ]
        return told["places"] + calling

    async def check(self, text: str) -> dict[str, Any]:
        """Whether a place answers: ``ok`` and ``about``, or the ``reason``."""
        if self._kt.session is None:
            place = await asyncio.to_thread(SavedPlaces().find, text)
            return await self._here("check", text=place.written)
        asked = {"text": text, "node": self._node}
        return await self._kt.post("/api/places/check", asked, REACH_S)

    async def know_host(self, text: str, key: str) -> dict[str, Any]:
        """Know a server by the key that the user saw; what :meth:`check` says then."""
        if self._kt.session is None:
            return await self._here("know_host", text=text, key=key)
        asked = {"text": text, "node": self._node, "key": key}
        return await self._kt.post("/api/places/know-host", asked, REACH_S)

    async def save(self, text: str, name: str, *, made_here: bool = False) -> None:
        if self._kt.session is None:
            facts = {"made_here": made_here}
            await asyncio.to_thread(lambda: SavedPlaces().save(text, name, **facts))
            return
        body = {"text": text, "name": name, "made_here": made_here}
        await self._kt.post("/api/places", body)

    async def new_container(self) -> str:
        """Make a container of KT's own; its text."""
        if self._kt.session is None:
            service = self._kt.engine()
            job = await service.start_job("places.new_container", {"image": ""})
            return (await finish_job(service, job))["text"]
        asked = {"image": "", "node": self._node}
        job = await self._kt.post("/api/places/containers", asked)
        while job["state"] == "running":
            where = f"/api/jobs/{named(job['job_id'])}"
            job = await self._kt.get(where, seen=job["version"], wait=10)
        if job["state"] != "done":
            raise LineError((job.get("error") or {}).get("message") or job["state"])
        return job["result"]["text"]

    async def work_at(self, text: str) -> dict[str, Any] | None:
        """Let the creature work there, or on its own computer with an empty ``text``."""
        if self._kt.session is not None:
            return await self._of_creature(body={"works_at": text})
        where = {"creature_id": self._entry.creature.creature_id, "works_at": text}
        if text:
            place = await asyncio.to_thread(SavedPlaces().find, text)
            where["works_at"] = place.written
        return (await self._here("work_at", **where))["works_at"]

    async def let_packages(self, allowed: bool) -> dict[str, Any]:
        if self._kt.session is not None:
            return await self._of_creature(body={"package_tools_here": allowed})
        where = {"creature_id": self._entry.creature.creature_id, "allowed": allowed}
        return (await self._here("let_package_tools", **where))["works_at"]

    async def again(self) -> dict[str, Any]:
        """Try the line again."""
        if self._kt.session is not None:
            return await self._of_creature("/again")
        where = {"creature_id": self._entry.creature.creature_id}
        return (await self._here("again", **where))["works_at"]


__all__ = ["AskPlaces"]
