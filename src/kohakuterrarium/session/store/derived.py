"""Operations derived from stored rows: token usage, fork."""

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.session.store.fork import perform_fork
from kohakuterrarium.session.store.token_views import (
    token_usage as _token_usage_impl,
    token_usage_all_loops as _token_usage_all_loops_impl,
)
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.session.store import SessionStore

logger = get_logger(__name__)


class StoreDerivedMixin:
    """Thin entry points that delegate to usage and fork implementations."""

    def fork(
        self,
        target_path: str,
        *,
        at_event_id: int,
        mutate: Callable[[dict], dict] | None = None,
        name: str | None = None,
        pending_job_ids: set[str] | None = None,
        may_be_empty: bool = False,
        moment: float | None = None,
    ) -> "SessionStore":
        """Create an independent child session through ``at_event_id``.

        It has the team of that place, or of ``moment``; infinity is the present one.
        """
        return perform_fork(
            self,
            target_path,
            at_event_id=at_event_id,
            mutate=mutate,
            name=name,
            pending_job_ids=pending_job_ids,
            may_be_empty=may_be_empty,
            moment=moment,
        )

    def token_usage(
        self,
        agent: str | None = None,
        *,
        include_subagents: bool = False,
        include_attached: bool = False,
        by_turn: bool = False,
    ) -> dict[str, Any]:
        """Return token counters for ``agent``.

        The agent namespace is required. Optional mappings expose sub-agent and
        attached-agent counters, while ``by_turn`` uses rollups with event-based
        fallback.
        """
        return _token_usage_impl(
            self,
            agent,
            include_subagents=include_subagents,
            include_attached=include_attached,
            by_turn=by_turn,
        )

    def token_usage_all_loops(self) -> list[tuple[str, dict[str, int]]]:
        """Flat enumeration of every controller loop in the session.

        Paths identify main, sub-agent, and attached-agent loops. Each usage
        dictionary contains only that loop's counters, without aggregation.
        """
        return _token_usage_all_loops_impl(self)
