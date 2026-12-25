"""Persist session metadata, events, state, and indexes in KohakuVault.

``SessionStore`` is assembled here from the parts in this package; see
``README.md`` for the part map and the assembly rules.
"""

from collections.abc import Mapping
from pathlib import Path

from kohakuterrarium.session.store.events.branch_index import BranchIndexMixin
from kohakuterrarium.session.store.derived import StoreDerivedMixin
from kohakuterrarium.session.store.events.append import EventAppendMixin
from kohakuterrarium.session.store.events.digest_store import EventDigestMixin
from kohakuterrarium.session.store.events.read import EventReadMixin
from kohakuterrarium.session.store.inherited.store import InheritedHistoryMixin
from kohakuterrarium.session.store.joined.store import JoinedNamesMixin
from kohakuterrarium.session.store.lifecycle.affinity import StoreAffinityMixin
from kohakuterrarium.session.store.lifecycle.handle import StoreHandleMixin
from kohakuterrarium.session.store.lifecycle.resources import StoreResourceMixin
from kohakuterrarium.session.store.lifecycle.version import (
    FORMAT_VERSION,
    detect_format_version,
)
from kohakuterrarium.session.store.meta import StoreMetaMixin
from kohakuterrarium.session.store.records.channels import ChannelRecordsMixin
from kohakuterrarium.session.store.records.conversation.conversation import (
    ConversationRecordsMixin,
)
from kohakuterrarium.session.store.records.conversation.rows import (
    ConversationRowsMixin,
)
from kohakuterrarium.session.store.records.guests import GuestRecordsMixin
from kohakuterrarium.session.store.records.jobs import JobRecordsMixin
from kohakuterrarium.session.store.records.pearls import PearlChangesMixin
from kohakuterrarium.session.store.records.questions import QuestionRecordsMixin
from kohakuterrarium.session.store.records.resume_point import open_point
from kohakuterrarium.session.store.records.rooms import RoomRecordsMixin
from kohakuterrarium.session.store.records.state_rows import StateRowsMixin
from kohakuterrarium.session.store.records.subagents import SubagentRecordsMixin
from kohakuterrarium.session.store.lifecycle.table_policy import TablePolicy
from kohakuterrarium.utils.file.computer import disk_full
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class SessionStore(
    StoreAffinityMixin,
    StoreResourceMixin,
    StoreHandleMixin,
    EventAppendMixin,
    EventReadMixin,
    EventDigestMixin,
    ConversationRecordsMixin,
    ConversationRowsMixin,
    ChannelRecordsMixin,
    RoomRecordsMixin,
    SubagentRecordsMixin,
    StateRowsMixin,
    JobRecordsMixin,
    QuestionRecordsMixin,
    GuestRecordsMixin,
    PearlChangesMixin,
    StoreMetaMixin,
    JoinedNamesMixin,
    InheritedHistoryMixin,
    StoreDerivedMixin,
    BranchIndexMixin,
):
    """Persistent session storage backed by KohakuVault.

    One ``.kohakutr`` file contains metadata, per-agent state, append-only
    events, channel history, child-run records, conversation caches, turn
    rollups and job records.
    """

    def __init__(
        self,
        path: str | Path,
        *,
        flush_every_n_events: int | None = None,
        flush_every_n_seconds: float | None = None,
        writer_lock: bool = False,
        read_only: bool = False,
        snapshot: bool = False,
        table_policy: Mapping[str, TablePolicy] | None = None,
    ) -> None:
        self._init_affinity()
        self._init_handle(
            path,
            read_only=read_only,
            snapshot=snapshot,
            writer_lock=writer_lock,
            table_policy=table_policy,
        )
        self._init_events(flush_every_n_events, flush_every_n_seconds)
        self._init_digest()
        self._init_conversation()
        self._init_conversation_rows()
        self._init_channels()
        self._init_rooms()
        self._init_subagents()
        self._init_state_rows()
        self._init_joined()
        self._init_inherited()

        # Construction failures must not strand tables or the writer lock.
        try:
            self._open_tables()
            self._restore_counters()
            open_point(self)
        except BaseException:
            self._discard_failed_open()
            raise
        self._ready = True
        logger.debug("SessionStore opened", path=self._path)

    def _restore_counters(self) -> None:
        """Restore every sequence counter from the opened tables."""
        self._restore_event_counters()
        if self._join_names():
            self._restore_event_counters()
        self._show_inherited()
        self._begin_pearls_by_others()
        self._restore_channel_counters()
        self._restore_subagent_counters()
        self._number_inherited_runs()

        if self._event_seq or self._channel_seq:
            logger.debug(
                "Counters restored",
                event_agents=list(self._event_seq.keys()),
                channel_count=len(self._channel_seq),
            )

    @classmethod
    def open_readonly(
        cls, path: "str | Path", *, snapshot: bool = False
    ) -> "SessionStore":
        """Open an existing session read-only: no writes, and it stays as recent.

        ``snapshot`` is for a read that is over at once, of many files: it leaves no
        ``-wal`` and ``-shm`` beside a file at rest, and sees no writer that starts.
        """
        return cls(path, read_only=True, snapshot=snapshot)

    @classmethod
    def open_to_read(cls, path: "str | Path") -> "SessionStore":
        """Open an existing session for a view of it.

        A file of an older format stays as it is, for the KT that wrote it. One of the
        present format keeps what the view had to work out, unless the disk is full.
        """
        if detect_format_version(path) < FORMAT_VERSION:
            return cls(path, read_only=True)
        try:
            return cls(path)
        except Exception as exc:
            if disk_full(exc) is None:
                raise
            return cls(path, read_only=True, snapshot=True)
