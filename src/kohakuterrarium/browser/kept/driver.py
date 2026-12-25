"""The driver and the proxy of a session that uses the kept browser."""

import asyncio
from collections.abc import Callable

from kohakuterrarium.browser.driver.launch import LaunchPlan
from kohakuterrarium.browser.driver.protocol import BrowserDriver, Driver, EventSink
from kohakuterrarium.browser.kept.browser import KeptBrowser, KeptElsewhereError
from kohakuterrarium.browser.kept.run import Lease
from kohakuterrarium.browser.network.policy import NetworkPolicy, ReachNow
from kohakuterrarium.browser.network.proxy import (
    REJUDGE_INTERVAL_S,
    EgressRecord,
    FilteringProxy,
)

WITHOUT_LOGINS = (
    "Another KohakuTerrarium on this computer uses the browser with the kept "
    "logins, so this one started without any login."
)


class KeptProxy(FilteringProxy):
    """A session's proxy, or its view of the one of the shared browser."""

    def __init__(self, policy: NetworkPolicy) -> None:
        super().__init__(policy)
        self._shared: FilteringProxy | None = None
        self._told = 0
        self._left_out: set[int] = set()

    def follow(self, shared: FilteringProxy) -> None:
        """Read the records of ``shared`` from now on."""
        self._shared, self._told = shared, shared.mark()

    def recent(self) -> list[EgressRecord]:
        return super().recent() if self._shared is None else self._shared.recent()

    def mark(self) -> int:
        return super().mark() if self._shared is None else self._shared.mark()

    def since(self, mark: int) -> list[EgressRecord]:
        if self._shared is None:
            return super().since(mark)
        return self._shared.since(mark)

    def drain_blocked(self) -> list[EgressRecord]:
        if self._shared is None:
            return super().drain_blocked()
        told, self._told = self._told, self._shared.mark()
        left_out, self._left_out = self._left_out, set()
        return [
            record
            for record in self._shared.since(told)
            if record.blocked and id(record) not in left_out
        ]

    def forget_blocked(self, records: list[EgressRecord]) -> None:
        super().forget_blocked(records)
        self._left_out.update(id(record) for record in records)


class KeptDriver:
    """Gives one session its part in the kept browser.

    While another KohakuTerrarium has the kept logins open, the session gets a
    browser of its own without logins, or none when there is no driver for it
    ``alone``. ``kept`` finds the kept browser at a launch.
    Its part ends as soon as ``may_share`` says no: rules of the creature's own do
    not hold in a browser that it shares. ``reach`` is what its pages may open now.
    """

    keeps_logins = True

    def __init__(
        self,
        kept: Callable[[], KeptBrowser],
        alone: Driver | None,
        may_share: Callable[[], bool],
        reach: ReachNow | None = None,
    ) -> None:
        self._kept = kept
        self._reach = reach
        self._may_share = may_share
        self._watch: asyncio.Task | None = None
        self._alone = alone
        self._proxy: KeptProxy | None = None

    def proxy(self, policy: NetworkPolicy) -> KeptProxy:
        """The proxy of the session's next launch."""
        self._proxy = KeptProxy(policy)
        return self._proxy

    async def launch(self, plan: LaunchPlan, sink: EventSink) -> BrowserDriver:
        try:
            lease, run = await self._kept().lease(plan, sink, self._reach)
        except KeptElsewhereError:
            if self._alone is None:
                raise
            sink.notice(WITHOUT_LOGINS)
            return await self._alone.launch(plan, sink)
        sink.launch_started(lease)
        if run.notice:
            sink.notice(run.notice)
        self._proxy.follow(run.proxy)
        self._watch = asyncio.create_task(self._watching(lease))
        return lease

    async def _watching(self, lease: Lease) -> None:
        while not await lease.over_within(REJUDGE_INTERVAL_S):
            if not self._may_share():
                lease.sink.disconnected()
                await lease.close_context()
