"""The agents that were allowed, kept in the config folder.

An agent either signed in, and proves itself with a short-lived token it renews, or has an
address with a key of its own. Tokens are stored as hashes. A key is kept as it is, so that
its address can be shown again. Methods that change something write a small file and block.
"""

import hashlib
import secrets
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.api.remote_access.shared_file import SharedFile
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

ACCESS_SECONDS = 3600
# How stale the stored time of last use may be.
TOUCH_SECONDS = 3600
# Programs that registered themselves and are known again after they were removed.
_KEPT_CLIENTS = 50


@dataclass(frozen=True)
class Agent:
    """One allowed agent. ``place`` is the address it was allowed at."""

    id: str
    name: str
    place: str
    added_at: float
    used_at: float
    # Who it is as an OAuth client, and the site it signed in from; empty with a key.
    client_id: str = ""
    host: str = ""
    scope: str = ""
    access_hash: str = ""
    access_until: float = 0.0
    refresh_hash: str = ""
    # The renewal before, good until the tokens made from it are used.
    earlier_hash: str = ""
    key: str = field(default="", repr=False)
    # What the user added for it.
    screen: bool = False
    # Its place among the Symbionts, and the account it manages; empty without.
    manager: str = ""
    user_id: int | None = None

    @property
    def has_address(self) -> bool:
        """Whether its key makes an address of its own, which the page can show again."""
        return bool(self.key) and self.place.startswith("https://")


@dataclass(frozen=True)
class Tokens:
    access: str
    refresh: str


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8", "replace")).hexdigest()


def _same(secret: str, expected: str) -> bool:
    return bool(expected) and secrets.compare_digest(_hash(secret), expected)


class AgentStore:
    """Every allowed agent of one config folder, and the programs that registered."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self._file = SharedFile(path)
        self._clock = clock
        self._lock = threading.RLock()
        self._agents: dict[str, Agent] = {}
        self._clients: dict[str, dict[str, Any]] = {}
        # Uses that the file does not know yet.
        self._used: dict[str, float] = {}

    # Asking

    def all(self) -> list[Agent]:
        """The allowed agents, oldest first."""
        with self._lock:
            self._load()
            return [
                replace(a, used_at=max(a.used_at, self._used.get(a.id, 0.0)))
                for a in self._agents.values()
            ]

    def ids(self) -> list[str]:
        return [agent.id for agent in self.all()]

    def get(self, agent_id: str) -> Agent | None:
        return next((a for a in self.all() if a.id == agent_id), None)

    def by_access(self, token: str, place: str) -> Agent | None:
        """The agent whose short-lived token this is, when it is good at ``place``."""
        for agent in self.all():
            if agent.place == place and _same(token, agent.access_hash):
                return agent if agent.access_until > self._clock() else None
        return None

    def by_refresh(self, token: str, place: str) -> Agent | None:
        """The agent that may renew its token with ``token``."""
        for agent in self.all():
            if agent.place == place and (
                _same(token, agent.refresh_hash) or _same(token, agent.earlier_hash)
            ):
                return agent
        return None

    def by_key(self, key: str, place: str) -> Agent | None:
        """The agent whose address ends with ``key``."""
        for agent in self.all():
            if agent.place == place and agent.key:
                if secrets.compare_digest(agent.key.encode(), key.encode()):
                    return agent
        return None

    def client(self, client_id: str) -> dict[str, Any] | None:
        """What a program told about itself when it was allowed the last time."""
        with self._lock:
            self._load()
            return self._clients.get(client_id)

    # Changing

    def add(
        self,
        name: str,
        place: str,
        *,
        client: dict[str, Any],
        host: str,
        scope: str = "",
    ) -> tuple[Agent, Tokens]:
        """Let an agent in that signed in; one that registered itself keeps its row."""
        client_id = str(client["client_id"])
        with self._changing():
            # A published identity is the same for everybody who uses that program.
            earlier = next(
                (
                    a
                    for a in self._agents.values()
                    if a.client_id == client_id
                    and a.place == place
                    and not client_id.startswith("https://")
                ),
                None,
            )
            self._clients.pop(client_id, None)
            self._clients[client_id] = client
            agent = earlier or self._new(name, place, client_id=client_id, host=host)
            agent = replace(agent, scope=scope)
            return self._renewed(agent)

    def add_key(self, name: str, place: str, *, key: str = "") -> Agent:
        """Let an agent in by a key: an address of its own, or ``key`` that it has."""
        with self._changing():
            agent = self._new(name, place, key=key or secrets.token_urlsafe(32))
            self._agents[agent.id] = agent
            return agent

    def renew(self, agent_id: str, token: str) -> tuple[Agent, Tokens] | None:
        """New tokens for the refresh ``token``, which stays good until these are used."""
        with self._changing():
            agent = self._agents.get(agent_id)
            return self._renewed(agent, _hash(token)) if agent else None

    def note_use(self, agent: Agent) -> bool:
        """Note a use in memory; whether :meth:`keep_use` has something to write."""
        now, stored = self._clock(), self._agents.get(agent.id)
        self._used[agent.id] = now
        if stored is None:
            return False
        is_first = stored.used_at == stored.added_at
        is_stale = now - stored.used_at >= TOUCH_SECONDS
        return is_first or is_stale or bool(stored.earlier_hash)

    def keep_use(self, agent: Agent) -> None:
        """Write the last use down; the renewal before the token's own is over."""
        with self._changing():
            current = self._agents.get(agent.id)
            if current is None:
                return
            used = self._used.get(agent.id, current.used_at)
            current = replace(current, used_at=used)
            if current.access_hash == agent.access_hash:
                current = replace(current, earlier_hash="")
            self._agents[agent.id] = current

    def change(self, agent_id: str, **values: Any) -> Agent | None:
        """Change what the user set for an agent."""
        with self._changing():
            agent = self._agents.get(agent_id)
            if agent is not None:
                agent = self._agents[agent_id] = replace(agent, **values)
            return agent

    def remove(self, agent_id: str) -> Agent | None:
        """Forget an agent: its tokens and its key open nothing any more."""
        with self._changing():
            return self._agents.pop(agent_id, None)

    def remove_place(self, place: str) -> list[Agent]:
        """Forget every agent of an address that will not come back."""
        if not any(agent.place == place for agent in self.all()):
            return []
        with self._changing():
            gone = [a for a in self._agents.values() if a.place == place]
            for agent in gone:
                del self._agents[agent.id]
            return gone

    @contextmanager
    def _changing(self) -> Iterator[None]:
        with self._lock, self._file.changing():
            self._load()
            yield
            self._save()

    def _new(self, name: str, place: str, **more: Any) -> Agent:
        taken = {agent.name for agent in self._agents.values()}
        free, number = name, 2
        while free in taken:
            free, number = f"{name} {number}", number + 1
        now = self._clock()
        return Agent(secrets.token_hex(8), free, place, now, now, **more)

    def _renewed(self, agent: Agent, earlier: str = "") -> tuple[Agent, Tokens]:
        tokens = Tokens(secrets.token_urlsafe(32), secrets.token_urlsafe(32))
        agent = replace(
            agent,
            access_hash=_hash(tokens.access),
            access_until=self._clock() + ACCESS_SECONDS,
            refresh_hash=_hash(tokens.refresh),
            earlier_hash=earlier,
        )
        self._agents[agent.id] = agent
        return agent, tokens

    def _load(self) -> None:
        try:
            content = self._file.news()
            if content is not None:
                agents = content["agents"] if content else []
                clients = content["clients"] if content else []
                self._agents = {row["id"]: Agent(**row) for row in agents}
                self._clients = {row["client_id"]: row for row in clients}
        except (ValueError, KeyError, TypeError) as exc:
            # Nobody gets in with a list that makes no sense.
            logger.warning("The list of allowed agents is damaged", error=str(exc))
            self._agents, self._clients = {}, {}

    def _save(self) -> None:
        in_use = {agent.client_id for agent in self._agents.values()}
        spare = [c for c in self._clients if c not in in_use]
        for client_id in spare[: max(0, len(spare) - _KEPT_CLIENTS)]:
            del self._clients[client_id]
        rows = [asdict(agent) for agent in self._agents.values()]
        clients = list(self._clients.values())
        self._file.write({"agents": rows, "clients": clients})


__all__ = ["ACCESS_SECONDS", "Agent", "AgentStore", "Tokens"]
