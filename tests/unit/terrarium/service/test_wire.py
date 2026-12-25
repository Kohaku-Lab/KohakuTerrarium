"""Unit tests for :mod:`kohakuterrarium.terrarium.service.wire`."""

import pytest

from kohakuterrarium.terrarium.events import (
    EngineEvent,
    EventFilter,
    EventKind,
)
from kohakuterrarium.terrarium.service.service import CreatureInfo
from kohakuterrarium.terrarium.graph.topology import (
    TopologyState,
    add_creature,
    enroll_members,
)
from kohakuterrarium.terrarium.service.wire import (
    RemoteAddCreatureError,
    pack_creature_build_input,
    pack_creature_info,
    pack_engine_event,
    pack_event_filter,
    pack_graph_topology,
    unpack_creature_build_input,
    unpack_creature_info,
    unpack_engine_event,
    unpack_event_filter,
    unpack_graph_topology,
)

# ── CreatureInfo round-trip ─────────────────────────────────────


class TestCreatureInfoRoundTrip:

    def test_former_names_are_sent_and_optional(self):
        c = CreatureInfo(
            creature_id="cid",
            name="last",
            config_name="first",
            former_names=("first", "middle"),
            graph_id="g",
            is_running=True,
            is_privileged=False,
            parent_creature_id=None,
            listen_channels=(),
            send_channels=(),
        )
        wire = pack_creature_info(c)
        assert wire["former_names"] == ["first", "middle"]
        assert unpack_creature_info(wire) == c
        # A worker of an older version does not send the field.
        del wire["former_names"]
        assert unpack_creature_info(wire).former_names == ()

    def test_running_usage_crosses_the_wire(self):
        usage = {"prompt": 900, "completion": 100, "cached": 40, "total": 1000}
        usage |= {"cost_usd": 0.0125, "covered_tokens": 7}
        c = CreatureInfo(
            creature_id="cid",
            name="n",
            graph_id="g",
            is_running=True,
            is_privileged=False,
            parent_creature_id=None,
            listen_channels=(),
            send_channels=(),
            token_usage=usage,
            context_tokens=350,
        )
        packed = pack_creature_info(c)
        assert packed["token_usage"] == usage
        assert packed["context_tokens"] == 350
        out = unpack_creature_info(packed)
        assert out.token_usage == usage
        assert out.context_tokens == 350

    def test_older_worker_without_usage_decodes_as_zero(self):
        out = unpack_creature_info(
            {
                "creature_id": "cid",
                "name": "n",
                "graph_id": "g",
                "is_running": True,
                "is_privileged": False,
            }
        )
        assert out.token_usage == {}
        assert out.context_tokens == 0

    def test_older_worker_without_capabilities_defaults_to_capable(self):
        out = unpack_creature_info(
            {
                "creature_id": "cid",
                "name": "n",
                "graph_id": "g",
                "is_running": True,
                "is_privileged": False,
            }
        )
        assert out.capabilities == {"history_edit": True}


# ── GraphTopology round-trip ────────────────────────────────────


class TestGraphTopologyRoundTrip:

    def test_member_groups_round_trip_and_legacy_payload(self):
        s = TopologyState()
        gid = add_creature(s, "a")
        add_creature(s, "b", graph_id=gid)
        add_creature(s, "c", graph_id=gid)
        key = enroll_members(s, gid)
        out = unpack_graph_topology(pack_graph_topology(s.graphs[gid]))
        assert out.member_groups == {"a": key, "b": key, "c": key}
        legacy = pack_graph_topology(s.graphs[gid])
        legacy.pop("member_groups")
        assert unpack_graph_topology(legacy).member_groups == {}


# ── EngineEvent / EventFilter ───────────────────────────────────


class TestEngineEventRoundTrip:
    def test_round_trip(self):
        e = EngineEvent(
            kind=EventKind.CREATURE_STARTED,
            creature_id="c1",
            graph_id="g",
            channel=None,
            payload={"x": 1},
            ts=10.0,
        )
        out = unpack_engine_event(pack_engine_event(e))
        assert out.kind == e.kind
        assert out.creature_id == e.creature_id
        assert out.payload == {"x": 1}

    def test_a_kind_of_a_newer_kt_is_passed_over(self):
        event = pack_engine_event(EngineEvent(kind=EventKind.CREATURE_STARTED))
        assert unpack_engine_event({**event, "kind": "of_a_later_kt"}) is None
        wanted = {"kinds": ["of_a_later_kt", "creature_started"]}
        assert unpack_event_filter(wanted).kinds == {EventKind.CREATURE_STARTED}


class TestEventFilterRoundTrip:

    def test_round_trip_full(self):
        f = EventFilter(
            kinds={EventKind.CREATURE_STARTED, EventKind.CREATURE_STOPPED},
            creature_ids={"c1", "c2"},
            graph_ids={"g1"},
            channels={"ch"},
        )
        out = unpack_event_filter(pack_event_filter(f))
        assert out.kinds == f.kinds
        assert out.creature_ids == f.creature_ids
        assert out.graph_ids == f.graph_ids
        assert out.channels == f.channels


# ── pack_creature_build_input ───────────────────────────────────


class TestPackCreatureBuildInput:
    def test_package_reference_round_trip_without_host_install(self):
        ref = "@worker-only/creatures/general"
        packed = pack_creature_build_input(ref)
        assert packed == {"kind": "path", "value": ref}
        assert unpack_creature_build_input(packed) == ref

    def test_relative_path_rejected(self):
        with pytest.raises(RemoteAddCreatureError, match="absolute"):
            pack_creature_build_input("relative/path")

    def test_unsupported_type(self):
        with pytest.raises(RemoteAddCreatureError, match="unsupported"):
            pack_creature_build_input(42)


# ── unpack_creature_build_input ─────────────────────────────────


class TestUnpackCreatureBuildInput:

    def test_unknown_kind(self):
        with pytest.raises(RemoteAddCreatureError):
            unpack_creature_build_input({"kind": "weird"})


# ── Drive typed-error round-trip across the wire ────────────────


class TestDriveErrorWire:
    def _round_trip(self, exc):
        from kohakuterrarium.terrarium.service.wire import (
            drive_error_from_body,
            pack_drive_error,
        )

        return drive_error_from_body({"error": pack_drive_error(exc)})

    def test_conflict_preserves_revisions(self):
        from kohakuterrarium.terrarium.drive.errors import DriveConflictError

        got = self._round_trip(
            DriveConflictError("stale", expected_revision=3, actual_revision=5)
        )
        assert isinstance(got, DriveConflictError)
        assert got.expected_revision == 3 and got.actual_revision == 5
        assert str(got) == "stale"

    def test_idempotency_conflict_preserves_key(self):
        from kohakuterrarium.terrarium.drive.errors import (
            DriveIdempotencyConflictError,
        )

        got = self._round_trip(
            DriveIdempotencyConflictError("dup", idempotency_key="k1")
        )
        assert isinstance(got, DriveIdempotencyConflictError)
        assert got.idempotency_key == "k1"

    def test_transition_preserves_statuses(self):
        from kohakuterrarium.terrarium.drive.errors import DriveTransitionError

        got = self._round_trip(
            DriveTransitionError("bad", from_status="active", to_status="completed")
        )
        assert isinstance(got, DriveTransitionError)
        assert got.from_status == "active" and got.to_status == "completed"

    def test_each_kind_reconstructs_its_subtype(self):
        from kohakuterrarium.terrarium.drive import errors as drive_errors

        cases = [
            drive_errors.DriveNotFoundError("nf"),
            drive_errors.DriveValidationError("val"),
            drive_errors.DrivePermissionError("perm"),
            drive_errors.DriveRegistrationDisabledError("disabled"),
            drive_errors.DriveBackpressureError("bp"),
            drive_errors.DriveDeliveryError("del"),
            drive_errors.CrossNodeDriveNotSupportedError("xnode"),
            drive_errors.DriveError("base"),
        ]
        for exc in cases:
            got = self._round_trip(exc)
            assert type(got) is type(exc), f"{exc!r} lost its subtype"
            assert str(got) == str(exc)
