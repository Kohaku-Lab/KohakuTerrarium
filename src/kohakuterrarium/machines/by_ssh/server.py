"""One server that is a machine by SSH: reached, made ready, and reached again."""

import asyncio
import hashlib
import platform
import re
import time
from contextlib import suppress
from dataclasses import replace
from functools import partial
from typing import Any, Protocol

from kohakuterrarium.errors import KTError
from kohakuterrarium.hypha import pool
from kohakuterrarium.hypha.errors import LineError, ThereError
from kohakuterrarium.hypha.lines.known_host import accept_host, host_key
from kohakuterrarium.hypha.lines.line import Line
from kohakuterrarium.hypha.lines.ssh import open_ssh, through
from kohakuterrarium.hypha.link import Link
from kohakuterrarium.hypha.place import parse_place
from kohakuterrarium.laboratory._internal.protocol import host_can_serve
from kohakuterrarium.laboratory.pairing.address import BROUGHT
from kohakuterrarium.laboratory.pairing.keys import new_key, public_of
from kohakuterrarium.machines.by_ssh.bringing import BESIDE, SIZE, bring_kt, this_kt
from kohakuterrarium.machines.by_ssh.errors import FOR_THE_USER, ServerError
from kohakuterrarium.machines.by_ssh.line import ServerLine
from kohakuterrarium.machines.by_ssh.record import Server
from kohakuterrarium.machines.by_ssh.there.place import USUAL
from kohakuterrarium.utils.config_dir import with_home
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_THERE = "kohakuterrarium.machines.by_ssh.there"
WORKING, CONNECTED, AGAIN = "working", "connected", "again"
# It waits for the user: after a reason that is theirs, and after they disconnected it.
STOPPED, OFF = "stopped", "off"
# Another login may land on the computer where the worker is.
_LOGINS, _NEXT_LOGIN_S = 4, 3.0
_REMOVE_S = 110.0
_LOOK_S = 2.0
# How long a server that is removed has to connect, and then to send what is missing here.
_CONNECT_S, _HAND_OVER_S, _SOON_S = 60.0, 60.0, 0.2
# A folder that a shell takes as it is written.
_PLAIN = re.compile(r"[\w./~+-]+")


class Desk(Protocol):
    """What the server of this KT does for the machines."""

    async def host_key(self) -> str:
        """The public key by which machines know this KT."""
        ...

    async def knows(self, pairing: str) -> bool:
        """Whether there is a machine with this pairing."""
        ...

    async def pair(
        self, server: Server, key: str, address: str, before: list[dict[str, str]]
    ) -> tuple[str, str]:
        """Pair the machine of ``server`` with its public ``key``; id and name.

        ``before`` are the pairings that lie at the server.
        """
        ...

    async def stays_off(self, server: Server) -> bool:
        """Whether the user disconnected or blocked it."""
        ...

    async def let_back(self, server: Server) -> bool:
        """Let it in again; whether the user had disconnected it."""
        ...

    async def part(self, server: Server) -> None:
        """Disconnect it, as the user had."""
        ...

    async def hand_over(self, server: Server, within: float) -> bool:
        """Have it send what this KT lacks of its sessions; whether all of it came."""
        ...

    async def serve(self, line: ServerLine, address: str) -> None:
        """Hold the line of a machine until it ends."""
        ...


class Hears(Protocol):
    """Who keeps the servers."""

    def changed(self, server: Server) -> None:
        """``server`` is to be kept as it is now."""
        ...

    def told(self) -> None:
        """Something that people see is different."""
        ...

    def is_claimed(self, pairing: str, by_other_than: str) -> str:
        """The name of another server with this pairing, or nothing."""
        ...

    def removed(self, server: Server) -> None:
        """The machine was removed here elsewhere than in the list of servers."""
        ...


class KeptServer:
    """Keeps the line to one server as long as this KT runs."""

    def __init__(self, server: Server, desk: Desk, hears: Hears) -> None:
        self.server, self._desk, self._hears = server, desk, hears
        self.place = parse_place(server.text).at("")
        self.state, self.reason = WORKING, None
        self.step: dict[str, Any] = {"name": "reach"}
        # What is known of the other end: its computer, KT there and its folder.
        self.there: dict[str, Any] = {}
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._tries = self._logins = 0
        self._in_at = 0.0

    # What the user does

    def start(self) -> None:
        self._task = asyncio.create_task(self._keep())

    async def stop(self) -> None:
        """Let the line go; the worker there goes on."""
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def again(self) -> None:
        """Try now."""
        self._tries = self._logins = 0
        if self.state in (AGAIN, STOPPED, OFF):
            # Nobody takes the reason of the try before for that of this one.
            self._step("reach")
        self._wake.set()

    async def want_back(self) -> None:
        """Try now, also when the user had disconnected it."""
        with suppress(KTError):
            await self._desk.let_back(self.server)
        self.again()

    async def know_host(self, key: str) -> None:
        """Accept the key of the server that the user saw; raises :class:`LineError`."""
        await accept_host(self.place, key)
        self.again()

    async def use_folder(self, folder: str) -> None:
        """Have KT lie in another folder there, while nothing of it is there yet."""
        if folder and folder != self.server.folder and not self.server.pairing:
            await self.stop()
            self.server = replace(self.server, folder=folder)
            self._hears.changed(self.server)
            self.start()

    async def bring_over(self) -> bool:
        """Have this KT get all that was written there, connected once more for it if need
        be; whether it has. The work there has ended, unless it was not reached."""
        if not self.server.pairing:
            return True
        was_off = asked = False
        try:
            was_off = await self._desk.let_back(self.server)
            if self.state != CONNECTED:
                self.again()
                await asyncio.wait_for(self._while_working(), _CONNECT_S)
            if self.state == CONNECTED:
                asked = True
                if await self._desk.hand_over(self.server, _HAND_OVER_S):
                    return True
            logger.info("not all of a server came over", client_name=self.server.name)
        except (KTError, OSError, KeyError, asyncio.TimeoutError) as error:
            logger.info("a server did not hand over", error=str(error))
        if asked:
            # It records nothing here any more, until it is started anew.
            await self.stop()
            await self._end_there()
        if was_off:
            await self._desk.part(self.server)
        if asked:
            self.start()
        return False

    async def _while_working(self) -> None:
        while self.state == WORKING:
            await asyncio.sleep(_SOON_S)

    async def take_away(self, *, there: bool) -> dict[str, Any]:
        """End the worker, and with ``there`` delete what KT put there.

        ``reached`` is False when the server did not answer; ``left`` is KT's folder when it
        is still there, and ``do`` the command that deletes it.
        """
        await self.stop()
        # It was paired once KT lay there.
        reached, left = False, bool(self.server.pairing)
        try:
            work = self._take_away(there)
            reached, left = await asyncio.wait_for(work, _REMOVE_S)
        except (LineError, ThereError, OSError, ValueError) as error:
            logger.info("a server was not reached to remove KT", error=str(error))
        except asyncio.TimeoutError:
            logger.info("a server did not answer in time to remove KT")
        folder = self.server.folder or USUAL
        left = folder if left else ""
        do = ""
        if left and _PLAIN.fullmatch(folder):
            target, port = self.place.ssh_target()
            words = ["ssh", *(("-p", port) if port else ()), target, "rm -rf", folder]
            do = " ".join(words)
        return {"reached": reached, "left": left, "do": do}

    async def _end_there(self) -> None:
        """End the worker of a machine that was removed here: what the host said on the
        line last may not have reached it."""
        try:
            await asyncio.wait_for(self._take_away(False), _REMOVE_S)
        except (LineError, ThereError, OSError, ValueError) as error:
            logger.info("a removed server was not reached", error=str(error))
        except asyncio.TimeoutError:
            logger.info("a removed server did not answer in time")

    async def _take_away(self, there: bool) -> tuple[bool, bool]:
        """Whether the worker ended, and whether anything of KT is left."""
        names, link = await self._names(), await self._link()
        try:
            facts = await link.ask(f"{_THERE}.look:look", **names)
            if self._hears.is_claimed(facts.get("pairing", ""), self.server.id):
                # What is there belongs to the same server under another login.
                return True, False
            if there:
                done = await link.ask(f"{_THERE}.worker:remove", **names)
                return done["ended"], done["left"]
            return await link.ask(f"{_THERE}.worker:end", **names), True
        finally:
            await link.close()

    def to_dict(self) -> dict[str, Any]:
        """How it stands, for clients."""
        reason = self.reason.payload() if self.reason else None
        return {
            "id": self.server.id,
            "text": self.server.text,
            "name": self.server.name,
            "account": self.server.account,
            "pairing": self.server.pairing,
            "state": self.state,
            "step": self.step if self.state == WORKING else None,
            "reason": reason,
            "there": self.there,
        }

    # The line

    async def _keep(self) -> None:
        # It may be removed while the next try is waited for.
        while not await self._is_over():
            self._wake.clear()
            self._in_at = 0.0
            reason: LineError | ServerError
            try:
                await self._once()
                reason = LineError("The line was closed", "closed")
            except (LineError, ServerError) as error:
                reason = self._with_help(error)
            except _OtherLogin:
                await asyncio.sleep(_NEXT_LOGIN_S)
                continue
            except (ThereError, OSError, EOFError, ValueError, KeyError) as error:
                reason = _as_reason(error)
            except Exception as error:
                logger.exception("a server could not be made a machine")
                reason = ServerError("failed", f"{type(error).__name__}: {error}")
            if await self._is_over():
                return
            if await self._desk.stays_off(self.server):
                await self._until_wanted()
                continue
            await self._wait(reason)

    def _with_help(self, error: LineError | ServerError) -> LineError | ServerError:
        """A login that failed, with the one line that puts a key there, or with the word
        that no key is enough."""
        if error.code != "login":
            return error
        wants = error.facts.get("wants", "")
        facts = {"host": error.facts.get("host", ""), "wants": wants}
        if wants and "publickey" not in wants.split(","):
            return ServerError("asks_always", **facts)
        facts["do"] = with_home(f"kt machine add {self.server.text}")
        return ServerError("key_wanted", error.facts.get("detail", ""), **facts)

    async def _wait(self, reason: LineError | ServerError) -> None:
        """Until the next try, or until the user did what only they can do."""
        if self._in_at and time.monotonic() - self._in_at > pool.HELD_S:
            self._tries = 0
        if reason.code in pool.FOR_THE_USER | FOR_THE_USER:
            if reason.code == "host_unknown":
                with suppress(LineError, OSError):
                    reason.facts["key"] = await host_key(self.place)
            self._tell(STOPPED, reason)
            await self._wake.wait()
            return
        wait = pool.WAITS_S[min(self._tries, len(pool.WAITS_S) - 1)]
        self._tries += 1
        self._tell(AGAIN, reason)
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self._wake.wait(), wait)

    async def _until_wanted(self) -> None:
        self._tell(OFF, None)
        while not self._wake.is_set() and await self._desk.stays_off(self.server):
            with suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self._wake.wait(), _LOOK_S)

    async def _is_over(self) -> bool:
        """Whether the machine was removed here, and with it what is left of it there."""
        known = self.server.pairing
        if not known or await self._desk.knows(known):
            return False
        await self._end_there()
        self._hears.removed(self.server)
        return True

    def _tell(self, state: str, reason: LineError | ServerError | None) -> None:
        self.state, self.reason = state, reason
        self._hears.told()

    def _step(self, name: str, **facts: Any) -> None:
        step = {"name": name, **facts}
        if self.state != WORKING or step != self.step:
            self.step = step
            self._tell(WORKING, None)

    async def _names(self) -> dict[str, str]:
        """What the functions there take: KT's folder, and that of this host's worker."""
        whose = f"{await self._desk.host_key()} {self.server.account or ''}"
        worker = hashlib.sha256(whose.encode()).hexdigest()[:12]
        return {"folder": self.server.folder, "worker": worker}

    async def _link(self, node: str = "", port: str = "") -> Link:
        """A hand at the server, or at the computer ``node`` behind it."""
        extra = None
        if node:
            extra = await asyncio.to_thread(through, self.place, node, port)

        async def opens(run: str) -> Line:
            return await open_ssh(self.place, run, extra=extra)

        needs = str(SIZE + BESIDE)
        return await pool.link_over(opens, partial(self._step, "python", needs=needs))

    async def _once(self) -> None:
        """Reach the server, have the worker run and hold the line until it ends."""
        if self._tries == 0:
            self._step("reach")
        names = await self._names()
        link = await self._link()
        try:
            for last in (False, True):
                link, facts = await self._look(link, names)
                socket = await self._running(link, facts, names)
                try:
                    stream = await link.stream(f"{_THERE}.carry:carry", socket=socket)
                    await stream.receive()
                    break
                except (ThereError, OSError, EOFError):
                    # A worker may end by itself after it was looked for.
                    if last or link.lost is not None:
                        raise
            await self._desk.serve(ServerLine(stream, self._is_in), self._address)
            if link.lost is not None:
                raise link.lost
        finally:
            await link.close()

    async def _look(
        self, link: Link, names: dict[str, str]
    ) -> tuple[Link, dict[str, Any]]:
        """What is there, and the line to the computer where the worker is."""
        facts = await link.ask(f"{_THERE}.look:look", **names)
        if facts["worker"]["state"] == "elsewhere":
            return await self._at_its_node(link, facts, names)
        return link, facts

    async def _running(
        self, link: Link, facts: dict[str, Any], names: dict[str, str]
    ) -> str:
        """Have the worker run; the file where it waits for the line."""
        self._logins = 0
        if other := self._hears.is_claimed(facts["pairing"], self.server.id):
            raise ServerError("already", name=other)
        worker = facts["worker"]
        if worker["state"] == "here" and _fits(worker):
            await self._pair(link, facts, names)
        else:
            await link.ask(f"{_THERE}.worker:end", **names)
            kt = await self._kt_there(link, facts)
            await self._pair(link, facts, names)
            worker = await self._start(link, names, kt)
            facts = await link.ask(f"{_THERE}.look:look", **names)
        self._note(facts)
        return worker["socket"]

    def _is_in(self) -> None:
        self._in_at = time.monotonic()
        self._tell(CONNECTED, None)

    @property
    def _address(self) -> str:
        return BROUGHT + self.place.target

    def _note(self, facts: dict[str, Any]) -> None:
        """Keep what people are told of the other end."""
        kt = facts.get("from", "")
        own = next((one for one in facts["installs"] if one["name"] == kt), None)
        self.there = {
            "host": facts["host"],
            "folder": facts["base"],
            "command": "" if own else kt,
            "kt": own.get("version", "") if own else "",
            "megabytes": own.get("megabytes", 0) if own else 0,
        }

    async def _at_its_node(
        self, link: Link, facts: dict[str, Any], names: dict[str, str]
    ) -> tuple[Link, dict[str, Any]]:
        """Get to the computer where the worker runs, one of several behind this login;
        else have that worker end, so that one can start here."""
        node = facts["worker"]["host"]
        self._step("node", node=node)
        try:
            other = await self._link(node, facts["port"])
            found = await other.ask(f"{_THERE}.look:look", **names)
            if found["worker"]["state"] == "here":
                await link.close()
                return other, found
            await other.close()
        except (LineError, ThereError) as error:
            logger.info("no way to the node of a worker", node=node, error=str(error))
        self._logins += 1
        if self._logins < _LOGINS:
            raise _OtherLogin
        self._step("move", node=node)
        if not await link.ask(f"{_THERE}.worker:end", **names):
            raise ServerError("on_other_node", node=node)
        return link, await link.ask(f"{_THERE}.look:look", **names)

    async def _pair(
        self, link: Link, facts: dict[str, Any], names: dict[str, str]
    ) -> None:
        """Give the worker there its key, unless it has the one this KT knows."""
        lies = facts["pairing"]
        if lies and await self._desk.knows(lies):
            if lies != self.server.pairing:
                self._keep_pairing(lies, self.server.name)
            return
        key = new_key()
        before = await link.ask(f"{_THERE}.look:pairings", **names)
        given = public_of(key), self._address, before
        pairing, name = await self._desk.pair(self.server, *given)
        joined = {
            "id": pairing,
            "address": self._address,
            "host": platform.node(),
            "host_key": await self._desk.host_key(),
            "key": key,
        }
        await link.ask(f"{_THERE}.worker:keep", **names, pairing=joined, name=name)
        self._keep_pairing(pairing, name)

    def _keep_pairing(self, pairing: str, name: str) -> None:
        self.server = replace(self.server, pairing=pairing, name=name)
        self._hears.changed(self.server)

    async def _start(
        self, link: Link, names: dict[str, str], kt: tuple[str, str]
    ) -> dict[str, Any]:
        """Start the worker from ``kt``, as :meth:`_kt_there` has it; its state."""
        install, command = kt
        self._step("start")
        begin = f"{_THERE}.worker:start"
        try:
            worker = await link.ask(begin, **names, install=install, command=command)
        except ThereError as error:
            if error.kind != "NotStartedError":
                raise
            raise ServerError("not_started", str(error)) from error
        if worker["state"] != "here":
            raise ServerError("on_other_node", node=worker.get("host", ""))
        folder = {"folder": self.server.folder}
        await link.ask(f"{_THERE}.worker:drop_unused", **folder, wanted=install)
        return worker

    async def _kt_there(self, link: Link, facts: dict[str, Any]) -> tuple[str, str]:
        """An install of KT's own there, or the command of one of the user."""
        self._step("look")
        installs = [one for one in facts["installs"] if _fits(one)]
        try:
            kt = await this_kt()
            if any(one["name"] == kt.name for one in installs):
                return kt.name, ""
            theirs = await link.ask(f"{_THERE}.look:users_kts")
            if fits := next(filter(_fits, theirs), None):
                return "", fits["command"]
            await bring_kt(link, self.server.folder, facts, self._step)
        except ServerError as error:
            if not installs:
                raise
            logger.warning("a server keeps its older KT", reason=str(error))
            return installs[0]["name"], ""
        return kt.name, ""


class _OtherLogin(Exception):
    """The next login may land on the right computer."""


def _fits(kt: dict[str, Any]) -> bool:
    return host_can_serve(kt["laboratory"])


def _as_reason(error: BaseException) -> ServerError:
    text = str(error) or type(error).__name__
    code = "not_written" if isinstance(error, PermissionError) else "failed"
    return ServerError(code, text)


__all__ = [
    "AGAIN",
    "CONNECTED",
    "OFF",
    "STOPPED",
    "WORKING",
    "Desk",
    "Hears",
    "KeptServer",
]
