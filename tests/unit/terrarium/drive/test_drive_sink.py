"""Contract for the Phase E delivery seam types (design §5.2).

``DeliveryOutcome`` separates physical admission from turn settlement, and
``emit_observation`` is fail-open — a broken observer never propagates."""

from kohakuterrarium.terrarium.drive.sink import emit_observation


class TestEmitObservation:

    def test_broken_observer_is_swallowed(self):
        def boom(_obs):
            raise RuntimeError("observer boom")

        # fail-open: the exception must not escape (design §8.8)
        emit_observation(boom, "drive_status_changed", "d1", {"status": "paused"})
