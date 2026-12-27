"""Shared graph resources and creature-private runtime sessions."""

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from kohakuterrarium.core.channel import ChannelRegistry
from kohakuterrarium.core.config.session_servers import SessionServers
from kohakuterrarium.core.memory.team.board import TeamBoard
from kohakuterrarium.core.session import Session
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class Environment:
    """Hold shared channels, team notes, MCP servers, extension state, and per-creature sessions."""

    env_id: str = field(default_factory=lambda: f"env_{uuid4().hex[:8]}")
    shared_channels: ChannelRegistry = field(default_factory=ChannelRegistry)
    team_notes: TeamBoard = field(default_factory=TeamBoard)
    mcp_servers: SessionServers = field(default_factory=SessionServers)
    _sessions: dict[str, Session] = field(default_factory=dict)
    _context: dict[str, Any] = field(default_factory=dict)

    def get_session(self, key: str) -> Session:
        """Return the creature-private session for ``key``, creating it if needed."""
        if key not in self._sessions:
            self._sessions[key] = Session(key=key)
            logger.debug(
                "Session created in environment",
                env_id=self.env_id,
                session_key=key,
            )
        return self._sessions[key]

    def fresh_session(self, key: str) -> Session:
        """Return an isolated runtime session without replacing an occupied slot."""
        if key not in self._sessions:
            return self.get_session(key)
        logger.debug(
            "Fresh session created in environment", env_id=self.env_id, session_key=key
        )
        return Session(key=key)

    def remove_session(self, key: str, session: Session) -> None:
        """Release ``key`` when it still points to ``session``."""
        if self._sessions.get(key) is session:
            self._sessions.pop(key, None)

    def list_sessions(self) -> list[str]:
        """Return all creature session keys in this environment."""
        return list(self._sessions.keys())

    def register(self, key: str, value: Any) -> None:
        """Register shared extension state under ``key``."""
        self._context[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        """Return shared extension state or ``default``."""
        return self._context.get(key, default)
