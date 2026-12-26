"""Unit tests for :mod:`kohakuterrarium.terrarium.drive.service.calls`.

The façade is exercised against a REAL Drive-enabled ``LocalTerrariumService``
(its genuine dependency): parse/build helpers, row redaction, detail
authorization, and the record operations end to end.
"""

from datetime import datetime, timezone

import pytest

from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.errors import DriveValidationError
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.service import calls as facade
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import _FakeAgent

pytestmark = pytest.mark.timeout(30)

OPERATOR = ActorRef("user", "ops")
OTHER = ActorRef("user", "bob")


async def _service_with_graph():
    engine = Terrarium(
        drive_config=DriveRuntimeConfig(enabled=True),
        drive_registrations=default_registrations(),
    )
    await engine.__aenter__()
    root = Creature(
        creature_id="root",
        name="root",
        agent=_FakeAgent(name="root"),
        is_privileged=True,
    )
    await engine.add_creature(root)
    worker = Creature(
        creature_id="worker", name="worker", agent=_FakeAgent(name="worker")
    )
    await engine.add_creature(worker, graph=root.graph_id)
    return LocalTerrariumService(engine), engine, root.graph_id


# ---------------------------------------------------------------------------


class TestParsing:

    def test_build_create_request_ignores_forged_created_by(self):
        req = facade.build_create_request(
            graph_id="g1",
            actor=OPERATOR,
            body={"kind": "generic", "title": "t", "created_by": "user:evil"},
        )
        assert req.created_by == OPERATOR

    def test_build_patch_only_set_fields_and_null_dicts(self):
        patch = facade.build_patch({"title": "x", "spec": None})
        changes = patch.changes()
        assert changes["title"] == "x"
        assert changes["spec"] == {}  # null dict field normalized, not None
        assert "priority" not in changes  # untouched stays UNSET

    def test_build_create_request_parses_iso_datetime(self):
        req = facade.build_create_request(
            graph_id="g1",
            actor=OPERATOR,
            body={
                "kind": "generic",
                "title": "t",
                "not_before": "2026-07-12T00:00:00Z",
            },
        )
        assert req.not_before == datetime(2026, 7, 12, tzinfo=timezone.utc)

    def test_creature_scope_requires_explicit_scope_id(self):
        # R1-33: a creature-scoped create must carry an explicit creature
        # scope_id — it must NOT silently default to the graph id.
        with pytest.raises(DriveValidationError):
            facade.build_create_request(
                graph_id="g1",
                actor=OPERATOR,
                body={"kind": "generic", "title": "t", "scope_type": "creature"},
            )


# ---------------------------------------------------------------------------


class TestRecordOps:

    async def test_detail_redacted_for_non_owner(self):
        svc, engine, gid = await _service_with_graph()
        try:
            created = await facade.create_record(
                svc,
                graph_id=gid,
                actor=OPERATOR,
                body={"kind": "generic", "title": "watch", "spec": {"secret": 1}},
                is_privileged=True,
                operator=True,
            )
            did = created["drive_id"]
            # A different, non-privileged user is not the owner -> no spec.
            got = await facade.get_record(svc, did, actor=OTHER, is_privileged=False)
            assert got is not None and "spec" not in got
            # The owner (privileged operator) still sees it.
            owner_view = await facade.get_record(
                svc, did, actor=OPERATOR, is_privileged=True
            )
            assert owner_view["spec"] == {"secret": 1}
        finally:
            await engine.shutdown()
