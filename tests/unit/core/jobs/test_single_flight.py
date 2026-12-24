"""Unit tests for :mod:`kohakuterrarium.core.jobs.single_flight`."""

import threading

from kohakuterrarium.core.jobs.single_flight import (
    SingleFlightDispatch,
    SingleFlightLease,
)


class TestSingleFlightDispatch:

    def test_second_acquire_returns_none(self):
        d = SingleFlightDispatch()
        first = d.try_acquire()
        second = d.try_acquire()
        assert first is not None
        assert second is None

    def test_release_with_matching_lease(self):
        d = SingleFlightDispatch()
        lease = d.try_acquire()
        assert d.release(lease) is True
        assert d.is_running is False

    def test_release_with_stale_lease_rejected(self):
        d = SingleFlightDispatch()
        lease_a = d.try_acquire()
        d.release(lease_a)
        lease_b = d.try_acquire()
        # Releasing with the OLD lease must not unlock the new flight.
        assert d.release(lease_a) is False
        assert d.is_running is True
        assert d.release(lease_b) is True

    def test_thread_safe_only_one_winner(self):
        # 32 threads race to acquire; exactly ONE wins.
        d = SingleFlightDispatch()
        winners: list[SingleFlightLease | None] = []
        ready = threading.Event()

        def worker():
            ready.wait()
            winners.append(d.try_acquire())

        threads = [threading.Thread(target=worker) for _ in range(32)]
        for t in threads:
            t.start()
        ready.set()
        for t in threads:
            t.join()
        leases = [w for w in winners if w is not None]
        assert len(leases) == 1
