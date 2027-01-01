"""Session metadata: identity, status and conversation-open marker."""

import platform
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kohakuterrarium.session.moved import followed_meta
from kohakuterrarium.core.config.foreign.parts import HERE
from kohakuterrarium.session.own.parts import OWN_PARTS, saved_parts, seals_with
from kohakuterrarium.session.own.seals import whose
from kohakuterrarium.session.store.identity import (
    legacy_conversation_id,
    new_conversation_id,
)
from kohakuterrarium.session.store.joined.names import JoinedNames
from kohakuterrarium.session.vault.io import key_text, read_prefix
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.store.records.conversation.storage import SEGMENTS_SINCE
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.limits import current_limits


class StoreMetaMixin:
    """Read and write the ``meta`` table."""

    # Owned by the handle part.
    _path: str
    # By KT home whose session it is; None where that is not known yet.
    _owned: tuple[Path, str] | None = None
    meta: Any
    conversation: Any
    # Owned by the joined part.
    joined: JoinedNames

    @property
    def account(self) -> str:
        """The number of the account whose session this is, or "": looked up once for each
        opening of the file, whose place does not change meanwhile."""
        home = config_path()
        if self._owned is None or self._owned[0] != home:
            self._owned = home, whose(self._path)
        return self._owned[1]

    def init_meta(
        self,
        session_id: str,
        config_type: str,
        config_path: str,
        pwd: str,
        agents: list[str],
        config_snapshot: dict | None = None,
        terrarium_name: str | None = None,
        terrarium_channels: list[dict] | None = None,
        terrarium_creatures: list[dict] | None = None,
    ) -> None:
        """Initialize session metadata. Called once when session is created.

        What it names is from this KT, and the session says so.

        ``config_type`` must be a supported resume discriminator.
        """
        if config_type not in ("agent", "terrarium"):
            raise ValueError(
                f"config_type must be 'agent' or 'terrarium', got "
                f"{config_type!r} — resume dispatches on this value"
            )

        now = datetime.now(timezone.utc).isoformat()
        # A file with whole conversations stays in the format that has them.
        whole = self.conversation.segments is None

        values = {
            "session_id": session_id,
            "format_version": SEGMENTS_SINCE - 1 if whole else FORMAT_VERSION,
            "config_type": config_type,
            "config_path": config_path,
            "config_snapshot": config_snapshot or {},
            "pwd": pwd,
            "created_at": now,
            "last_active": now,
            "status": "running",
            "conversation_open": True,
            "agents": agents,
            "hostname": platform.node(),
            "python_version": platform.python_version(),
        }
        if not self.meta.get("conversation_id"):
            values["conversation_id"] = new_conversation_id()
        if terrarium_name:
            values["terrarium_name"] = terrarium_name
        if terrarium_channels:
            values["terrarium_channels"] = terrarium_channels
        if terrarium_creatures:
            values["terrarium_creatures"] = terrarium_creatures
        own = [part.fingerprint for part in (HERE, *saved_parts(values))]
        limited = current_limits() is not None
        said = self.meta.get(OWN_PARTS)
        if seals := seals_with(said, own, owner=self.account, limited=limited):
            values[OWN_PARTS] = seals
        # One commit: every commit rewrites whole pages.
        self.meta.update(values)

    def update_status(self, status: str) -> None:
        """Update session status (running, paused, completed, crashed).

        It is no use of the session: a restart of the computer changes it too.
        """

        self.meta["status"] = status

    def set_conversation_open(self, is_open: bool) -> None:
        """Persist whether the user still considers this conversation open."""

        self.meta["conversation_open"] = bool(is_open)
        if is_open:
            self.ensure_conversation_id()

    def ensure_conversation_id(self) -> str | None:
        """Return the immutable persisted identity for a marked conversation.

        Legacy files are backfilled only when they carry the explicit open
        marker. Their path-derived UUID is deterministic across retries.
        """
        existing = self.meta.get("conversation_id")
        if isinstance(existing, str) and existing:
            return existing
        if not self.meta.get("conversation_open"):
            return None
        conversation_id = legacy_conversation_id(self._path)
        self.meta["conversation_id"] = conversation_id
        return conversation_id

    def set_viewer_default_agent(self, namespace: str) -> None:
        """Record ``namespace`` as the session viewer's default agent.

        The most recent attachment wins. The value remains separate from
        ``meta["agents"]`` so main-creature discovery and resume are unaffected.
        """

        if not isinstance(namespace, str) or not namespace:
            return
        self.meta["viewer_default_agent"] = namespace

    def touch(self) -> None:
        """Note that the session is used now: the user opened it, or a turn began or ended."""

        self.meta["last_active"] = datetime.now(timezone.utc).isoformat()

    def load_meta(self) -> dict[str, Any]:
        """Load all metadata as a dict.

        Event namespaces augment ``meta["agents"]`` so hot-plugged creatures are
        visible to resume even when metadata was not updated explicitly.
        """
        result = {
            key_text(key): value
            for key, value in read_prefix(self.meta, what="meta key")
        }
        known = list(result.get("agents") or [])
        discovered = self.discover_agents_from_events()
        for name in discovered:
            if name not in known:
                known.append(name)
        result["agents"] = known
        return followed_meta(self.joined.meta(result))
