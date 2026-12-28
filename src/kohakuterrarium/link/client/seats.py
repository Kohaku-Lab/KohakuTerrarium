"""The seats of this machine's agents, remembered between commands."""

import glob
import json
import os
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from kohakuterrarium.link.client.files import changed_at, home, read_file, replace_file
from kohakuterrarium.link.client.hooks import unhook
from kohakuterrarium.link.client.program import agent_session, runs
from kohakuterrarium.link.client.server import LinkError, POLL_SECONDS, post

# Longer than a request that fails and the pause after it: a waiting command renews its
# mark in time.
_MARK_HOLDS = 3.0 * POLL_SECONDS


def no_seat(exc: OSError) -> str:
    """What to say where ``kt-link`` may not write down its seat."""
    text = (
        f"kt-link keeps your seat in {home()} and cannot write there ({exc.strerror})."
    )
    if os.environ.get("CODEX_THREAD_ID"):
        text += (
            " The sandbox of Codex forbids it: run the same command again outside the "
            "sandbox."
        )
    return f"{text} Another folder: set KT_LINK_HOME."


class Place:
    """The seat of one agent in one session, kept in a file."""

    def __init__(self, path: Path) -> None:
        self.path = path
        # Whether KT ended the seat because the agent gave it up.
        self.left = False

    @property
    def label(self) -> str:
        return self.path.stem

    def load(self) -> dict[str, Any]:
        try:
            return json.loads(read_file(self.path))
        except FileNotFoundError as exc:
            raise LinkError("You are not in this session any more.") from exc

    def update(self, **changes: Any) -> dict[str, Any]:
        """Change some values; another command may have changed others meanwhile."""
        data = {**(self.load() if self.path.exists() else {}), **changes}
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temp = self.path.with_suffix(f".{os.getpid()}.tmp")
        with os.fdopen(
            os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w"
        ) as file:
            json.dump(data, file, indent=1)
        replace_file(temp, self.path)
        return data

    def was_left(self) -> bool:
        """Whether the agent itself gives up the seat, or nothing of it is left."""
        try:
            return bool(self.load().get("leaving"))
        except LinkError:
            return True

    def forget(self) -> None:
        """Give up the seat, with what was set up to wake the agent."""
        if self.path.exists() and (hook := self.load().get("hook")):
            unhook(Path(hook), self.label)
        self.path.unlink(missing_ok=True)
        for note in (".used", ".heard", ".wakes"):
            self.path.with_suffix(note).unlink(missing_ok=True)

    @property
    def _used(self) -> Path:
        return self.path.with_suffix(".used")

    def use(self) -> None:
        """Note that the agent runs a command in this seat now."""
        now = time.time()
        self._used.touch()
        os.utime(self._used, (now, now))

    def last_used(self) -> float:
        """When the agent last ran a command in this seat."""
        return changed_at(self._used)

    @contextmanager
    def listening(self) -> Iterator[None]:
        """Marks that a command of this seat waits for messages."""
        mark = self._mark()
        mark.touch()
        try:
            yield
        finally:
            mark.unlink(missing_ok=True)

    def still_listening(self) -> None:
        """Renew the mark of this process, if it has one."""
        if (mark := self._mark()).exists():
            mark.touch()

    def is_listening(self, *, besides_me: bool = False) -> bool:
        """Whether some command waits; the mark of a killed one does not count."""
        now, mine = time.time(), self._mark() if besides_me else None
        for mark in self.path.parent.glob(f"{glob.escape(self.label)}.*.wait"):
            fresh = mark != mine and now - changed_at(mark) < _MARK_HOLDS
            if fresh and runs(int(mark.name.split(".")[-2])):
                return True
        return False

    @contextmanager
    def waking(self) -> Iterator[Callable[[], bool]]:
        """Make this process the one that wakes the agent; yields whether it still is."""
        owner, me = self.path.with_suffix(".wakes"), str(os.getpid())

        def is_mine() -> bool:
            try:
                return read_file(owner) == me
            except FileNotFoundError:
                return False

        owner.write_text(me, encoding="utf-8")
        try:
            yield is_mine
        finally:
            if is_mine():
                owner.unlink(missing_ok=True)

    def is_woken(self) -> bool:
        """Whether a command runs that wakes the agent."""
        try:
            owner = read_file(self.path.with_suffix(".wakes"))
        except FileNotFoundError:
            return False
        fresh = time.time() - changed_at(self._mark(owner)) < _MARK_HOLDS
        return fresh and owner.isdigit() and runs(int(owner))

    def _mark(self, process: str = "") -> Path:
        return self.path.with_name(f"{self.label}.{process or os.getpid()}.wait")

    def ask(self, verb: str, **body: Any) -> dict[str, Any]:
        """Run one request in this seat; a key that KT calls void is forgotten."""
        data = self.load()
        try:
            return post(data["url"], "call", {"verb": verb, "body": body}, data["key"])
        except LinkError as exc:
            if exc.code == "link_void":
                self.left = self.was_left()
                self.forget()
            raise


def places() -> list[Place]:
    return [Place(path) for path in sorted(home().glob("*.json"))]


def new_place(name: str) -> Place:
    base = re.sub(r"[^\w-]+", "-", name) or "guest"
    label, number = base, 1
    while (home() / f"{label}.json").exists():
        number += 1
        label = f"{base}_{number}"
    return Place(home() / f"{label}.json")


def can_keep_a_seat() -> None:
    """Fail where no seat can be written down, before an invitation is used up."""
    probe = home() / f"{os.getpid()}.tmp"
    try:
        home().mkdir(parents=True, exist_ok=True, mode=0o700)
        probe.touch()
        probe.unlink()
    except OSError as exc:
        raise LinkError(f"{no_seat(exc)} The invitation is still good.") from exc


def my_place(label: str) -> Place:
    """The seat this command of the agent is for."""
    place = _find_place(label)
    place.use()
    return place


def _find_place(label: str) -> Place:
    """The seat ``label``, or the one this agent took: by its session, then folder."""
    known = places()
    label = label or os.environ.get("KT_LINK", "")
    if label:
        found = [p for p in known if p.label == label]
    else:
        session, folder = agent_session(), os.getcwd()
        data = {p: p.load() for p in known}
        found = (
            [p for p in known if session and data[p].get("agent") == session]
            or [p for p in known if data[p].get("folder") == folder]
            or known
        )
    if len(found) == 1:
        return found[0]
    names = ", ".join(p.label for p in known)
    if not known:
        raise LinkError("You are in no session. Ask the user for an invitation.")
    raise LinkError(f"Say who you are with --as NAME. Known here: {names}")
